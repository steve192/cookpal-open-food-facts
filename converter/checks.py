"""What has to be true of the finished file before anybody gets it."""

from __future__ import annotations

import gzip
import json
import random
import re
from pathlib import Path
from typing import Any

from converter.export import NUTRIENT_COLUMNS
from converter.product import MANDATORY, SERVING_KINDS

# A tenth less than last time means that something broke, not that people deleted products.
LEAST_SHARE_OF_LAST_TIME = 0.9
SAMPLE_SIZE = 500
KEYS = {
    "barcode": str,
    "name": str,
    "brand": str,
    "unit": str,
    "packageSize": float,
    "servingKind": str,
    "servingSize": float,
    "scans": int,
    "countries": list,
    **dict.fromkeys(NUTRIENT_COLUMNS, float),
}
_BARCODE = re.compile(r"[0-9]{8}|[0-9]{13}")
_COUNTRY = re.compile(r"[a-z]+(-[a-z]+)*")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
# Sold for decades with the same recipe: calories per 100 that make sense for them
WELL_KNOWN = {
    "3017620422003": ("Nutella", 530, 550),
    "5449000000996": ("Coca-Cola", 40, 45),
    "7622210449283": ("Prince", 440, 500),
    "3168930010265": ("Cruesli", 400, 500),
}


class CheckFailed(Exception):
    """The file must not be published."""


class Sample:
    """Random rows of the export, kept as they were, to compare the finished file with."""

    def __init__(self, seed: int | None = None) -> None:
        self._random = random.Random(seed)
        self._seen = 0
        self.rows: list[tuple[str, dict[str, str]]] = []

    def offer(self, barcode: str, row: dict[str, str]) -> None:
        self._seen += 1
        if len(self.rows) < SAMPLE_SIZE:
            self.rows.append((barcode, row))
        elif (at := self._random.randrange(self._seen)) < SAMPLE_SIZE:
            self.rows[at] = (barcode, row)


def check(file: Path, *, sample: Sample, expected_count: int, last_count: int | None) -> None:
    """Read the whole file again and raise CheckFailed at the first thing that is wrong."""

    wanted = {barcode for barcode, _ in sample.rows} | WELL_KNOWN.keys()
    found: dict[str, dict[str, Any]] = {}
    count = 0
    with gzip.open(file, "rt", encoding="utf-8", newline="\n") as lines:
        about = json.loads(next(lines))
        if "licence" not in about:
            raise CheckFailed("The file does not name its licence")
        for line in lines:
            product = json.loads(line)
            _check_format(product)
            count += 1
            if product["barcode"] in wanted:
                found[product["barcode"]] = product

    if count != expected_count:
        raise CheckFailed(f"{count} products in the file, {expected_count} were written")
    if last_count and count < LEAST_SHARE_OF_LAST_TIME * last_count:
        raise CheckFailed(f"Only {count} products, last time there were {last_count}")
    _check_well_known(found)
    for barcode, row in sample.rows:
        _check_like_export(found[barcode], row)


def _check_format(product: dict[str, Any]) -> None:
    for key, value in product.items():
        expected = KEYS.get(key)
        if expected is None or not isinstance(value, (int, float) if expected is float else expected):
            raise CheckFailed(f"Unexpected {key} in {product}")
    missing = {"barcode", "name", "unit", *MANDATORY} - product.keys()
    if missing:
        raise CheckFailed(f"No {', '.join(sorted(missing))} in {product}")
    if not _BARCODE.fullmatch(product["barcode"]) or product["unit"] not in ("g", "ml"):
        raise CheckFailed(f"Wrong barcode or unit in {product}")
    if not all(isinstance(country, str) and _COUNTRY.fullmatch(country) for country in product.get("countries", [])):
        raise CheckFailed(f"Wrong country in {product}")
    if ("servingKind" in product) != ("servingSize" in product) or product.get("servingKind", "piece") not in SERVING_KINDS:
        raise CheckFailed(f"Wrong serving in {product}")
    if _CONTROL.search(product["name"] + product.get("brand", "")):
        raise CheckFailed(f"Control characters in {product}")


def _check_well_known(found: dict[str, dict[str, Any]]) -> None:
    for barcode, (name, least, most) in WELL_KNOWN.items():
        product = found.get(barcode)
        if product is None:
            raise CheckFailed(f"{name} ({barcode}) is missing")
        if not least <= product["energyKcal"] <= most:
            raise CheckFailed(f"{name} ({barcode}) has {product['energyKcal']} kcal")


def _check_like_export(product: dict[str, Any], row: dict[str, str]) -> None:
    """Compares the numbers themselves, so that no value ends up under another's name."""

    for name, column in NUTRIENT_COLUMNS.items():
        if name in product and abs(product[name] - float(row[column])) > 0.051:
            raise CheckFailed(f"{name} of {product['barcode']} is {product[name]}, the export says {row[column]}")
