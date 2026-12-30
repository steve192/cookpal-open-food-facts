"""Reads the Open Food Facts export: tab separated, without quoting, one product per line."""

from __future__ import annotations

import gzip
from collections.abc import Iterator
from typing import BinaryIO

NUTRIENT_COLUMNS = {
    "energyKcal": "energy-kcal_100g",
    "fat": "fat_100g",
    "saturatedFat": "saturated-fat_100g",
    "carbohydrates": "carbohydrates_100g",
    "sugar": "sugars_100g",
    "fibre": "fiber_100g",
    "protein": "proteins_100g",
    "salt": "salt_100g",
}
COLUMNS = (
    "code",
    "product_name",
    "brands",
    "quantity",
    "product_quantity",
    "serving_size",
    "serving_quantity",
    "unique_scans_n",
    "countries_tags",
    *NUTRIENT_COLUMNS.values(),
)


def rows(export: BinaryIO) -> Iterator[dict[str, str] | None]:
    """The columns needed of every product; None for a line that is damaged."""

    # Only a line feed ends a line: names hold other line separators.
    with gzip.open(export, "rt", encoding="utf-8", errors="replace", newline="\n") as lines:
        header = _fields(next(lines, ""))
        missing = [column for column in COLUMNS if column not in header]
        if missing:
            raise ValueError(f"The export has no column {', '.join(missing)}")
        positions = {column: header.index(column) for column in COLUMNS}
        for line in lines:
            fields = _fields(line)
            if len(fields) == len(header):
                yield {column: fields[at] for column, at in positions.items()}
            else:
                yield None


def _fields(line: str) -> list[str]:
    return line.rstrip("\r\n").split("\t")
