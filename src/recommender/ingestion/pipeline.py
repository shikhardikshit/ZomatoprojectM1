"""Turn the raw CSV into restaurants.parquet and quality_report.json.

Run with: python -m recommender.ingestion.pipeline
"""

import json
import os
import statistics
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from recommender.config import PROCESSED_DIR, QUALITY_REPORT_PATH, RESTAURANTS_PATH, get_settings
from recommender.ingestion import clean
from recommender.ingestion.dedupe import DuplicateIdError, Row, dedupe
from recommender.ingestion.download import DownloadError, download_dataset
from recommender.ingestion.tags import derive_tags, parse_reviews

CHUNK_ROWS = 10_000
# The pinned revision gives 12,450 restaurants. A result far from that means a cleaning
# rule has broken or the data has changed.
EXPECTED_ROWS = (10_000, 16_000)

# menu_item and phone are never loaded.
COLUMNS = [
    "url",
    "address",
    "name",
    "online_order",
    "book_table",
    "rate",
    "votes",
    "location",
    "rest_type",
    "dish_liked",
    "cuisines",
    "approx_cost(for two people)",
    "reviews_list",
    "listed_in(type)",
]
NON_RATINGS = {"", "NEW", "-"}

SCHEMA = pa.schema(
    [
        ("restaurant_id", pa.string()),
        ("name", pa.string()),
        ("city", pa.string()),
        ("area", pa.string()),
        ("area_group", pa.string()),
        ("address", pa.string()),
        ("cuisines", pa.list_(pa.string())),
        ("rest_types", pa.list_(pa.string())),
        ("listing_types", pa.list_(pa.string())),
        ("rating", pa.float64()),
        ("votes", pa.int64()),
        ("cost_for_two", pa.int64()),
        ("popular_dishes", pa.list_(pa.string())),
        ("online_order", pa.bool_()),
        ("book_table", pa.bool_()),
        ("tags", pa.list_(pa.string())),
        ("delivery_only", pa.bool_()),
        ("url", pa.string()),
    ]
)


class IngestionError(RuntimeError):
    """The data is not fit to use. Existing processed files are left alone."""


def read_chunks(path: Path):
    """Yield raw chunks as plain text, so a restaurant called "NA" is not read as null."""
    header = pd.read_csv(path, nrows=0, encoding="utf-8").columns
    missing = [column for column in COLUMNS if column not in header]
    if missing:
        raise IngestionError(f"{path.name} has no column named: {', '.join(missing)}")
    yield from pd.read_csv(
        path,
        usecols=COLUMNS,
        dtype=str,
        keep_default_na=False,
        chunksize=CHUNK_ROWS,
        encoding="utf-8",
    )


def clean_row(raw: dict[str, str], stats: Counter) -> Row | None:
    """Clean and tag one raw row, or return None if it has no name or location."""
    name, area = clean.fix_text(raw["name"]), clean.fix_text(raw["location"])
    if not name or not area:
        stats["dropped_no_name" if not name else "dropped_no_location"] += 1
        return None

    rating = clean.parse_rating(raw["rate"])
    cost = clean.parse_cost(raw["approx_cost(for two people)"])
    if rating is None and raw["rate"].strip() not in NON_RATINGS:
        stats[f"unexpected_rating:{raw['rate']}"] += 1
    if cost is None and raw["approx_cost(for two people)"].strip():
        stats["unparsed_cost"] += 1

    reviews = parse_reviews(raw["reviews_list"])
    if reviews is None:
        stats["unparsed_reviews"] += 1

    rest_types = clean.parse_list(raw["rest_type"])
    listing_types = clean.parse_list(raw["listed_in(type)"])
    return {
        "name": name,
        "city": "Bangalore",
        "area": area,
        "area_group": clean.to_area_group(area),
        "address": clean.fix_text(raw["address"]),
        "cuisines": clean.parse_list(raw["cuisines"]),
        "rest_types": rest_types,
        "listing_types": listing_types,
        "rating": rating,
        "votes": clean.parse_votes(raw["votes"]),
        "cost_for_two": cost,
        "popular_dishes": clean.parse_list(raw["dish_liked"]),
        "online_order": clean.parse_bool(raw["online_order"]),
        "book_table": clean.parse_bool(raw["book_table"]),
        "tags": derive_tags(rest_types, listing_types, reviews or []),
        "url": clean.strip_query(raw["url"]),
    }


def check_rows(rows: list[Row], expected_rows: tuple[int, int]) -> None:
    """Raise IngestionError listing every failed data check."""
    problems = []
    low, high = expected_rows
    if not low <= len(rows) <= high:
        problems.append(f"{len(rows)} restaurants, expected {low} to {high}")
    if len({row["restaurant_id"] for row in rows}) != len(rows):
        problems.append("restaurant_id is not unique")
    if any(row["rating"] is not None and not 0 <= row["rating"] <= 5 for row in rows):
        problems.append("a rating is outside 0 to 5")
    if any(row["cost_for_two"] is not None and row["cost_for_two"] <= 0 for row in rows):
        problems.append("a cost is not positive")
    if any(not row["area"] or not row["area_group"] for row in rows):
        problems.append("an area has no area group")
    if problems:
        raise IngestionError("Data checks failed: " + "; ".join(problems))


def build_report(
    rows: list[Row], rows_in: int, stats: Counter, revision: str, low_max: int, medium_max: int
) -> dict:
    total = len(rows)
    costs = [row["cost_for_two"] for row in rows if row["cost_for_two"] is not None]
    ratings = [row["rating"] for row in rows if row["rating"] is not None]
    bands = Counter(
        "low" if cost <= low_max else "medium" if cost <= medium_max else "high" for cost in costs
    )
    dropped = {reason: stats[f"dropped_{reason}"] for reason in ("no_name", "no_location")}
    return {
        "dataset_revision": revision,
        "rows_in": rows_in,
        "rows_out": total,
        "rows_dropped": dropped,
        "duplicates_merged": rows_in - sum(dropped.values()) - total,
        "unparsed": {
            "cost": stats["unparsed_cost"],
            "reviews": stats["unparsed_reviews"],
            "rating": {
                key.split(":", 1)[1]: count
                for key, count in sorted(stats.items())
                if key.startswith("unexpected_rating:")
            },
        },
        "missing_values": {
            column: sum(1 for row in rows if row[column] in (None, "", []))
            for column in SCHEMA.names
        },
        "votes_without_rating": sum(1 for r in rows if r["votes"] and r["rating"] is None),
        "delivery_only": sum(1 for row in rows if row["delivery_only"]),
        "tag_counts": dict(sorted(Counter(tag for row in rows for tag in row["tags"]).items())),
        "budget_limits": {"low_max": low_max, "medium_max": medium_max},
        "budget_band_shares": {
            band: round(bands[band] / len(costs), 3) if costs else None
            for band in ("low", "medium", "high")
        },
        "median_votes": statistics.median(row["votes"] for row in rows) if rows else None,
        "mean_rating": round(statistics.fmean(ratings), 3) if ratings else None,
    }


def write_outputs(rows: list[Row], report: dict, parquet_path: Path, report_path: Path) -> None:
    """Write both files under temporary names, then swap them in once both are complete."""
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    parquet_tmp = parquet_path.with_name(parquet_path.name + ".tmp")
    report_tmp = report_path.with_name(report_path.name + ".tmp")
    try:
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), parquet_tmp)
        report_tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(parquet_tmp, parquet_path)
        os.replace(report_tmp, report_path)
    finally:
        parquet_tmp.unlink(missing_ok=True)
        report_tmp.unlink(missing_ok=True)


def run(
    csv_path: Path,
    revision: str,
    low_max: int,
    medium_max: int,
    out_dir: Path = PROCESSED_DIR,
    expected_rows: tuple[int, int] = EXPECTED_ROWS,
) -> dict:
    """Process `csv_path` and return the quality report. Writes nothing if a check fails."""
    rows: list[Row] = []
    stats: Counter = Counter()
    rows_in = 0
    for chunk in read_chunks(csv_path):
        rows_in += len(chunk)
        cleaned = (clean_row(raw, stats) for raw in chunk.to_dict("records"))
        rows.extend(row for row in cleaned if row is not None)

    restaurants = dedupe(rows)
    check_rows(restaurants, expected_rows)
    report = build_report(restaurants, rows_in, stats, revision, low_max, medium_max)
    write_outputs(
        restaurants, report, out_dir / RESTAURANTS_PATH.name, out_dir / QUALITY_REPORT_PATH.name
    )
    return report


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    try:
        print(f"Dataset revision {settings.dataset_revision}")
        csv_path = download_dataset(settings.dataset_revision)
        print(f"Processing {csv_path}")
        report = run(
            csv_path,
            settings.dataset_revision,
            settings.budget_low_max,
            settings.budget_medium_max,
        )
    except (DownloadError, IngestionError, DuplicateIdError, OSError) as exc:
        print(f"Ingestion failed. Existing processed data is unchanged.\n{exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Wrote {RESTAURANTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
