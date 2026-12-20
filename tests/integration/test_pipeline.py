import json
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from recommender.ingestion import pipeline
from recommender.ingestion.pipeline import SCHEMA, IngestionError, check_rows, run
from recommender.models import Restaurant

SAMPLE = Path(__file__).parents[1] / "fixtures" / "sample.csv"
LIMITS = {"revision": "test", "low_max": 400, "medium_max": 1000}


def ingest(out_dir, csv_path=SAMPLE, expected_rows=(1, 100)):
    return run(csv_path, out_dir=out_dir, expected_rows=expected_rows, **LIMITS)


@pytest.fixture
def result(tmp_path):
    report = ingest(tmp_path)
    rows = pq.read_table(tmp_path / "restaurants.parquet").to_pylist()
    return report, rows


def named(rows, name):
    return [row for row in rows if row["name"] == name]


def test_rows_fit_the_shared_model(result):
    _, rows = result
    assert all(Restaurant(**row) for row in rows)


def test_duplicates_merge_to_one(result):
    [spice] = named(result[1], "Spice Court")
    assert (spice["votes"], spice["rating"], spice["cost_for_two"]) == (790, 4.2, 850)
    assert spice["listing_types"] == ["Buffet", "Delivery", "Dine-out"]
    assert spice["tags"] == ["buffet", "family_friendly"]
    assert "?" not in spice["url"]


def test_outlets_stay_separate(result):
    assert len(named(result[1], "Pizza Chain")) == 2


def test_e2_24_differently_garbled_copies_merge(result):
    [cafe] = named(result[1], "Café Down The Alley")
    assert "Anvita’s" in cafe["address"]


def test_brewery_tags_and_blank_rating(result):
    [brewery] = named(result[1], "Gap Brewery")
    assert brewery["tags"] == ["nightlife"]
    assert (brewery["votes"], brewery["rating"]) == (475, 4.5)


def test_e2_16_e2_17_missing_and_literal_values(result):
    report, rows = result
    assert named(rows, "Nowhere Diner") == []
    assert report["rows_dropped"] == {"no_name": 0, "no_location": 1}
    assert len(named(rows, "NA")) == 1
    [bare] = named(rows, "Bare Place")
    assert bare["cuisines"] == [] and bare["rest_types"] == [] and bare["rating"] is None


def test_e2_06_line_breaks_and_quotes(result):
    [quote] = named(result[1], "Quote, Unquote")
    assert quote["address"] == '19, "Old" Building, Ulsoor, Bangalore'


def test_delivery_only(result):
    _, rows = result
    assert named(rows, "Quick Wok")[0]["delivery_only"] is True
    assert named(rows, "Spice Court")[0]["delivery_only"] is False


def test_no_phone_or_review_text(result, tmp_path):
    _, rows = result
    assert list(rows[0]) == SCHEMA.names
    text = json.dumps(rows)
    assert "9000000000" not in text and "RATED" not in text


def test_report(result):
    report, rows = result
    assert report["rows_out"] == len(rows)
    merged, dropped = report["duplicates_merged"], sum(report["rows_dropped"].values())
    assert report["rows_in"] == len(rows) + merged + dropped
    assert report["unparsed"] == {"cost": 1, "reviews": 1, "rating": {"6.1/5": 1}}


def test_two_runs_and_chunk_size_give_the_same_output(tmp_path, monkeypatch):
    ingest(tmp_path / "a")
    monkeypatch.setattr(pipeline, "CHUNK_ROWS", 2)
    ingest(tmp_path / "b")
    for name in ("restaurants.parquet", "quality_report.json"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_e2_05_missing_columns_are_listed(tmp_path):
    pd.read_csv(SAMPLE).drop(columns=["rate", "votes"]).to_csv(tmp_path / "bad.csv", index=False)
    with pytest.raises(IngestionError, match="rate, votes"):
        ingest(tmp_path, csv_path=tmp_path / "bad.csv")


@pytest.mark.parametrize("failure", ["check", "interrupt"])
def test_e2_34_e2_35_failure_keeps_existing_files(tmp_path, monkeypatch, failure):
    ingest(tmp_path)
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    if failure == "check":
        with pytest.raises(IngestionError, match="expected 500 to 600"):
            ingest(tmp_path, expected_rows=(500, 600))
    else:

        def stop(*args, **kwargs):
            Path(args[1]).write_text("half", encoding="utf-8")
            raise KeyboardInterrupt

        monkeypatch.setattr(pipeline.pq, "write_table", stop)
        with pytest.raises(KeyboardInterrupt):
            ingest(tmp_path)
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_data_checks_report_every_problem():
    good = {
        "restaurant_id": "r_1",
        "rating": 4.0,
        "cost_for_two": 300,
        "area": "BTM",
        "area_group": "BTM",
    }
    check_rows([good], (1, 1))
    bad = good | {"rating": 5.5, "cost_for_two": 0, "area_group": ""}
    with pytest.raises(IngestionError) as error:
        check_rows([good, bad], (1, 2))
    for text in ("not unique", "rating", "cost", "area group"):
        assert text in str(error.value)
