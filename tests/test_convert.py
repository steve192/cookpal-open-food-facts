import contextlib
import gzip
import hashlib
import io
import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from converter.__main__ import convert
from converter.checks import CheckFailed, Sample, check
from converter.product import product_of
from tests.export_file import HEADER, OATS, export_of, line, with_check_digit

DAY = datetime(2026, 3, 4, tzinfo=UTC)


@patch("converter.checks.WELL_KNOWN", {OATS["code"]: ("Invented oats", 370, 375)})
class ConvertTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "out"

    def convert(self, *lines, header=HEADER, last_count=None):
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            convert(io.BytesIO(export_of(*lines, header=header)), DAY, self.folder, last_count=last_count)
        return printed.getvalue()

    def manifest(self):
        return json.loads((self.folder / "products.json").read_text())

    def written_lines(self):
        written = (self.folder / self.manifest()["file"]).read_bytes()
        return [json.loads(text) for text in gzip.decompress(written).decode().split("\n")[:-1]]

    def test_writes_the_products_below_a_line_about_the_licence(self):
        cola = OATS | {"code": with_check_digit("4000000000001"[:12]), "product_name": "Invented cola", "quantity": "1 l"}

        self.convert(line(OATS), line(cola))

        about, *products = self.written_lines()
        self.assertIn("opendatacommons.org/licenses/odbl/1-0", about["licence"])
        self.assertEqual(about["exported"], "2026-03-04")
        self.assertEqual(products, [product_of(OATS), product_of(cola)])

    def test_the_manifest_describes_the_file(self):
        self.convert(line(OATS))

        manifest = self.manifest()
        file = (self.folder / manifest["file"]).read_bytes()
        self.assertEqual(manifest["sha256"], hashlib.sha256(file).hexdigest())
        self.assertEqual((manifest["bytes"], manifest["products"]), (len(file), 1))
        self.assertEqual(manifest["exported"], "2026-03-04")

    def test_other_products_get_another_file_name(self):
        self.convert(line(OATS))
        first = self.manifest()["file"]
        self.convert(line(OATS | {"fat_100g": "7.5"}))

        self.assertRegex(first, r"products-2026-03-04-[0-9a-f]{8}\.jsonl\.gz")
        self.assertNotEqual(self.manifest()["file"], first)

    def test_says_what_was_left_out(self):
        printed = self.convert(
            line(OATS), line(OATS), "damaged\tline\n", line(OATS | {"code": "1"}), line(OATS | {"fat_100g": ""})
        )

        self.assertIn("1 same barcode again", printed)
        self.assertIn("1 damaged line", printed)
        self.assertIn("1 no valid barcode", printed)
        self.assertIn("1 products", printed)

    def test_quotes_and_line_separators_in_names_do_not_break_lines(self):
        self.convert(line(OATS | {"product_name": '12" pizza \u2028 "best'}))

        self.assertEqual([product["name"] for product in self.written_lines()[1:]], ['12" pizza "best'])

    def test_stops_when_the_export_changed_its_columns(self):
        with self.assertRaisesRegex(ValueError, "no column salt_100g"):
            self.convert(header=tuple(column.replace("salt_100g", "salt") for column in HEADER))

    def test_an_export_cut_short_is_an_error(self):
        export = export_of(*[line(OATS)] * 1000)
        with self.assertRaises(EOFError), contextlib.redirect_stdout(io.StringIO()):
            convert(io.BytesIO(export[: len(export) // 2]), DAY, self.folder, last_count=None)
        self.assertFalse((self.folder / "products.json").exists())

    def test_writes_no_manifest_when_too_many_products_are_gone(self):
        with self.assertRaisesRegex(CheckFailed, "last time there were 2"):
            self.convert(line(OATS), last_count=2)
        self.assertFalse((self.folder / "products.json").exists())

    def test_well_known_products_have_to_be_there_with_their_calories(self):
        with self.assertRaisesRegex(CheckFailed, "Invented oats .* has 300"):
            self.convert(line(OATS | {"energy-kcal_100g": "300"}))
        with self.assertRaisesRegex(CheckFailed, "Invented oats .* is missing"):
            self.convert(line(OATS | {"code": with_check_digit("400000000000")}))

    def test_the_check_finds_broken_lines(self):
        product = product_of(OATS)
        for broken in (
            product | {"fat": "7"},
            product | {"colour": "brown"},
            product | {"unit": "oz"},
            product | {"barcode": "123"},
            product | {"name": "a\tb"},
            product | {"countries": ["Germany"]},
            product | {"countries": [1]},
            product | {"servingKind": "crumb"},
            {key: value for key, value in product.items() if key != "servingSize"},
            {key: value for key, value in product.items() if key != "protein"},
        ):
            with self.subTest(broken), self.assertRaises(CheckFailed):
                self.check(broken)

    def test_the_check_finds_values_under_a_wrong_name(self):
        product = product_of(OATS)
        with self.assertRaisesRegex(CheckFailed, "the export says"):
            self.check(product | {"sugar": product["salt"], "salt": product["sugar"]})

    def check(self, product):
        self.folder.mkdir(exist_ok=True)
        file = self.folder / "products.jsonl.gz"
        file.write_bytes(gzip.compress((json.dumps({"licence": "x"}) + "\n" + json.dumps(product) + "\n").encode()))
        sample = Sample()
        sample.offer(OATS["code"], OATS)
        check(file, sample=sample, expected_count=1, last_count=None)
