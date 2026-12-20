"""Load the processed restaurants and answer simple lookups."""

import hashlib
import re
import unicodedata
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from recommender.config import RESTAURANTS_PATH
from recommender.models import Restaurant

INGESTION_COMMAND = "python -m recommender.ingestion.pipeline"

# Large chains that also trade under longer names. Kept short on purpose: loose matching
# would merge unrelated places.
CHAIN_ALIASES = {
    "cafecoffeedaythelounge": "cafecoffeeday",
    "cafecoffeedaythesquare": "cafecoffeeday",
    "mcdonaldsplayplace": "mcdonalds",
    "a2bvegadyaranandabhavan": "a2badyaranandabhavan",
    "adyaranandabhavansweets": "a2badyaranandabhavan",
    "adyaranandbhavansweets": "a2badyaranandabhavan",
}


class RestaurantDataError(RuntimeError):
    """The processed data is missing or unusable. The message says how to fix it."""


def chain_key(name: str) -> str:
    """Name used to recognise outlets of one chain, ignoring case, accents and punctuation."""
    plain = unicodedata.normalize("NFKD", name.casefold())
    key = re.sub(r"[\W_]", "", "".join(c for c in plain if not unicodedata.combining(c)))
    return CHAIN_ALIASES.get(key, key) or name


class RestaurantRepository:
    """Read-only restaurant data, safe to share between users."""

    def __init__(self, rows: list[dict[str, Any]], version: str = ""):
        if not rows:
            raise RestaurantDataError(f"There are no restaurants. Run: {INGESTION_COMMAND}")
        self.version = version  # Changes whenever the data does
        self._rows = {row["restaurant_id"]: row for row in rows}

        frame = pd.DataFrame(rows)
        for column in ("rating", "cost_for_two", "votes"):
            frame[column] = pd.to_numeric(frame[column])
        frame["chain"] = frame["name"].map(chain_key)
        self.frame = frame

        # C and m in the weighted rating formula, taken once from the full data.
        mean = frame["rating"].mean()
        self.mean_rating = 0.0 if pd.isna(mean) else float(mean)
        self.median_votes = float(frame["votes"].median())

        self.areas: list[str] = sorted(frame["area"].unique())
        self.cuisines: list[str] = sorted({c for row in rows for c in row["cuisines"]})
        self._group_of = dict(zip(frame["area"], frame["area_group"], strict=True))
        sizes = frame.groupby("area_group")["area"].nunique()
        self.area_groups: list[str] = sorted(sizes[sizes > 1].index)

    @classmethod
    def load(cls, path: Path = RESTAURANTS_PATH) -> "RestaurantRepository":
        if not path.is_file():
            raise RestaurantDataError(f"{path} was not found. Run: {INGESTION_COMMAND}")
        try:
            version = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
            return cls(pq.read_table(path).to_pylist(), version)
        except (pa.ArrowException, OSError, KeyError) as exc:
            raise RestaurantDataError(
                f"{path} is damaged or out of date. Run: {INGESTION_COMMAND}"
            ) from exc

    def get(self, restaurant_id: str) -> Restaurant | None:
        row = self._rows.get(restaurant_id)
        return Restaurant(**row) if row else None

    def group_of(self, area: str) -> str | None:
        """The group an area belongs to, if that group holds more than one area."""
        group = self._group_of.get(area)
        return group if group in self.area_groups else None
