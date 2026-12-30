"""Turns a row of the export into a product, or says why it is left out."""

from __future__ import annotations

import html
import math
import re
import unicodedata
from typing import Any

from converter.export import NUTRIENT_COLUMNS

MANDATORY = ("energyKcal", "fat", "carbohydrates", "protein")
PURE_FAT_KCAL = 900
# What the grams of 100 g may add up to, as every one of them is rounded
MOST_GRAMS = 101
LONGEST_NAME = 150
LONGEST_BRAND = 100
LARGEST_PACKAGE = 100_000
LARGEST_SERVING = 1000

_VOLUME = re.compile(
    r"\d\s*(?:m|c|d)?l\b|\d\s*(?:lt|ltr|fl\.?\s*oz|floz|lit(?:er|re)s?|litros?|gal|gallons?|pints?|quarts?|qt)\b",
    re.IGNORECASE,
)
_WEIGHT = re.compile(r"\d\s*(?:m|k)?g\b|\d\s*(?:gr|gm|grams?|grammes?|gramm|gramos|oz|lbs?)\b", re.IGNORECASE)
# In English, as Open Food Facts names a country once it knows it; anything else was typed freely.
_COUNTRY = re.compile(r"en:([a-z]+(?:-[a-z]+)*)")
# What people count, in the languages most servings are written in
_COUNTED = {
    "slice": ("slices?", "scheiben?", "tranches?", "fett(?:a|e)", "rebanadas?", "sneetjes?"),
    "bar": ("bars?", "riegel", "barres?", "barrett(?:a|e)", "barritas?", "repen"),
    "piece": (
        "pieces?", "pcs?", "stücke?", "stk", "pièces?", "morceaux?", "piezas?", "unidad(?:es)?", "unités?", "stuks?", "pezz(?:o|i)",
        "cookies?", "biscuits?", "kekse?", "galletas?", "biscott(?:o|i)", "crackers?", "wafers?", "waffles?", "pancakes?",
        "sandwich(?:es)?", "buns?", "rolls?", "bagels?", "tortillas?", "wraps?", "croissants?", "muffins?", "cupcakes?", "donuts?",
        "brownies?", "cakes?", "eggs?", "sausages?", "patt(?:y|ies)", "burgers?", "meatballs?", "nuggets?", "fillets?", "sticks?",
    ),
}  # fmt: skip
SERVING_KINDS = (*_COUNTED, "portion")
# "2 cookies", "3 thin slices"; not the 2 of "1/2 slice" or of "1.2 bars"
_COUNT = re.compile(
    r"(?<![\d.,/])([1-9]\d?)\s*(?:[^\W\d]+\s+)?(?:"
    + "|".join(f"(?P<{kind}>{'|'.join(words)})" for kind, words in _COUNTED.items())
    + r")\b",
    re.IGNORECASE,
)
_BARCODE = re.compile(r"[0-9]{8}|[0-9]{12}|[0-9]{13}")


class LeftOut(Exception):
    """The row does not make a product that people can use."""


def product_of(row: dict[str, str]) -> dict[str, Any]:
    """One line of the finished file. What a row does not say is left out of it."""

    barcode = _barcode(row["code"].strip())
    name = _text(row["product_name"], LONGEST_NAME)
    if not name:
        raise LeftOut("no name")
    unit = _unit(row["quantity"], row["serving_size"])
    package_size = _package_size(row["product_quantity"])
    product = {
        "barcode": barcode,
        "name": name,
        "brand": _text(row["brands"], LONGEST_BRAND),
        "unit": unit,
        "packageSize": package_size,
        **_serving(row, package_size),
        "scans": int(_number(row["unique_scans_n"]) or 0),
        "countries": _countries(row["countries_tags"]),
        **_nutrients(row, unit),
    }
    return {key: value for key, value in product.items() if value not in (None, "", [])}


def _barcode(code: str) -> str:
    if not _BARCODE.fullmatch(code) or not _has_valid_check_digit(code):
        raise LeftOut("no valid barcode")
    # A UPC-A is an EAN-13 without its leading zero.
    barcode = code.zfill(13) if len(code) == 12 else code
    if len(barcode) == 13 and barcode.startswith("00000"):
        # An EAN-8 filled up with zeros
        barcode = barcode[5:]
    if len(barcode) == 13 and barcode.startswith("2"):
        raise LeftOut("barcode of a single shop")
    return barcode


def _has_valid_check_digit(code: str) -> bool:
    """Weights 1 and 3 in turn, from the right; the sum is a multiple of ten."""

    digits = [int(digit) for digit in reversed(code)]
    return (sum(digits[0::2]) + 3 * sum(digits[1::2])) % 10 == 0


def _text(raw: str, longest: int) -> str:
    # Characters nobody sees are in there too, and databases refuse some of them. An accent may be one of its own.
    visible = "".join(
        " " if unicodedata.category(letter) in ("Cc", "Cs") else letter
        for letter in unicodedata.normalize("NFC", html.unescape(raw))
    )
    return " ".join(visible.split())[:longest].strip()


def _unit(quantity: str, serving_size: str) -> str:
    """What the 100 of the values are. The export does not say, so it follows from the package."""

    for text in (quantity, serving_size):
        if _WEIGHT.search(text):
            return "g"
        if _VOLUME.search(text):
            return "ml"
    return "g"


def _package_size(raw: str) -> float | None:
    size = _number(raw)
    return round(size, 1) if size and 0.1 <= size <= LARGEST_PACKAGE else None


def _serving(row: dict[str, str], package_size: float | None) -> dict[str, Any]:
    """What one piece of it is, or else what the package calls a serving. Nothing where that says no more than 100 or the package."""

    size = _number(row["serving_quantity"])
    if not size or size <= 0 or package_size and size >= package_size - 0.05:
        return {}
    counted = _COUNT.search(row["serving_size"])
    if counted:
        kind, size = counted.lastgroup, size / int(counted[1])
    elif size == 100:
        return {}
    else:
        kind = "portion"
    size = round(size, 1)
    return {"servingKind": kind, "servingSize": size} if 0.1 <= size <= LARGEST_SERVING else {}


def _countries(raw: str) -> list[str]:
    return [country[1] for tag in raw.split(",") if (country := _COUNTRY.fullmatch(tag))]


def _nutrients(row: dict[str, str], unit: str) -> dict[str, float | None]:
    values = {name: _number(row[column]) for name, column in NUTRIENT_COLUMNS.items()}
    if any(values[name] is None for name in MANDATORY):
        raise LeftOut("no calories, fat, carbohydrates or protein")
    if any(values[name] < 0 for name in MANDATORY):
        raise LeftOut("impossible values")
    values = {
        name: None if value is None or value < 0 else round(value, 1 if name == "energyKcal" else 2)
        for name, value in values.items()
    }
    # Fibre stays out of the sum: some countries count it as carbohydrates.
    grams = sum(values[name] or 0 for name in ("fat", "carbohydrates", "protein", "salt"))
    if values["energyKcal"] > PURE_FAT_KCAL or unit == "g" and grams > MOST_GRAMS:
        raise LeftOut("impossible values")
    for part, whole in (("saturatedFat", "fat"), ("sugar", "carbohydrates")):
        if values[part] is not None and values[part] > values[whole]:
            values[part] = None
    if values["fibre"] is not None and values["fibre"] > 100:
        values["fibre"] = None
    return values


def _number(raw: str) -> float | None:
    try:
        number = float(raw)
    except ValueError:
        return None
    return number if math.isfinite(number) else None
