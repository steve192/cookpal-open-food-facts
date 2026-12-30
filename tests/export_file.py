"""Invented exports, in the shape of the real one."""

import gzip

from converter.export import COLUMNS

# Columns nobody needs, before, between and after the ones that are read
HEADER = ("url", *COLUMNS[:4], "categories", *COLUMNS[4:], "water_100g")
OATS = {
    "code": "4006381333931",
    "product_name": "Invented oats",
    "brands": "Example Mill",
    "quantity": "500 g",
    "product_quantity": "500",
    "serving_size": "50 g",
    "serving_quantity": "50",
    "unique_scans_n": "7",
    "countries_tags": "en:germany,en:united-kingdom",
    "energy-kcal_100g": "372",
    "fat_100g": "7",
    "saturated-fat_100g": "1.3",
    "carbohydrates_100g": "58.7",
    "sugars_100g": "0.7",
    "fiber_100g": "10",
    "proteins_100g": "13.5",
    "salt_100g": "0.02",
}


def with_check_digit(digits: str) -> str:
    total = sum(int(digit) * (3 if at % 2 == 0 else 1) for at, digit in enumerate(reversed(digits)))
    return digits + str(-total % 10)


def line(row: dict[str, str]) -> str:
    return "\t".join(row.get(column, "") for column in HEADER) + "\n"


def export_of(*lines: str, header: tuple[str, ...] = HEADER) -> bytes:
    return gzip.compress(("\t".join(header) + "\n" + "".join(lines)).encode())
