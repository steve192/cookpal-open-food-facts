import unittest

from converter.product import LeftOut, product_of
from tests.export_file import OATS, with_check_digit


class ProductTest(unittest.TestCase):
    def test_takes_every_value_from_its_column(self):
        self.assertEqual(
            product_of(OATS),
            {
                "barcode": "4006381333931",
                "name": "Invented oats",
                "brand": "Example Mill",
                "unit": "g",
                "packageSize": 500.0,
                "servingKind": "portion",
                "servingSize": 50.0,
                "scans": 7,
                "countries": ["germany", "united-kingdom"],
                "energyKcal": 372.0,
                "fat": 7.0,
                "saturatedFat": 1.3,
                "carbohydrates": 58.7,
                "sugar": 0.7,
                "fibre": 10.0,
                "protein": 13.5,
                "salt": 0.02,
            },
        )

    def test_leaves_out_what_the_export_does_not_say(self):
        product = product_of(
            OATS
            | dict.fromkeys(
                ("brands", "product_quantity", "serving_quantity", "countries_tags", "saturated-fat_100g", "sugars_100g", "fiber_100g", "salt_100g"), ""
            )
        )

        self.assertEqual(
            product.keys(),
            {"barcode", "name", "unit", "scans", "energyKcal", "fat", "carbohydrates", "protein"},
        )

    def test_keeps_zero_as_a_value(self):
        self.assertEqual(product_of(OATS | {"sugars_100g": "0"})["sugar"], 0)

    def test_leaves_out_products_without_the_main_values(self):
        for column in ("energy-kcal_100g", "fat_100g", "carbohydrates_100g", "proteins_100g"):
            for value in ("", "unknown", "nan", "inf"):
                with self.subTest(column=column, value=value):
                    self.assert_left_out({column: value}, "no calories, fat, carbohydrates or protein")

    def test_leaves_out_impossible_values(self):
        for change in (
            {"energy-kcal_100g": "901"},
            {"energy-kcal_100g": "-1"},
            {"fat_100g": "-0.1"},
            {"proteins_100g": "60"},
        ):
            with self.subTest(change):
                self.assert_left_out(change, "impossible values")

    def test_does_not_add_fibre_to_the_carbohydrates_it_may_be_part_of(self):
        chocolate = {"fat_100g": "32", "carbohydrates_100g": "59", "proteins_100g": "8", "fiber_100g": "9"}

        self.assertEqual(product_of(OATS | chocolate)["fibre"], 9)

    def test_100_ml_may_weigh_more_than_100_g(self):
        syrup = {"quantity": "700 ml", "carbohydrates_100g": "110", "fat_100g": "0", "proteins_100g": "0"}

        self.assertEqual(product_of(OATS | syrup)["carbohydrates"], 110)

    def test_drops_a_part_that_is_larger_than_its_whole(self):
        product = product_of(
            OATS | {"saturated-fat_100g": "7.1", "sugars_100g": "60", "fiber_100g": "-3", "salt_100g": "-1"}
        )

        self.assertTrue(product.keys().isdisjoint({"saturatedFat", "sugar", "fibre", "salt"}))

    def test_barcodes(self):
        upc = with_check_digit("01234567890")
        ean_8 = with_check_digit("4012345")
        for code, expected in ((upc, "0" + upc), ("0" + upc, "0" + upc), (ean_8, ean_8), ("00000" + ean_8, ean_8)):
            with self.subTest(code):
                self.assertEqual(product_of(OATS | {"code": code})["barcode"], expected)

    def test_leaves_out_what_is_no_barcode(self):
        for code in ("", "4006381333930", "12345", "400638133393१", "+400638133393", "14006381333938"):
            with self.subTest(code):
                self.assert_left_out({"code": code}, "no valid barcode")
        self.assert_left_out({"code": with_check_digit("211234567890")}, "barcode of a single shop")

    def test_cleans_names(self):
        for raw, clean in (
            ("  Two   spaces ", "Two spaces"),
            ("Salt &amp; vinegar", "Salt & vinegar"),
            ("Null\x00 byte\x85", "Null byte"),
            ("Müsli\u2028Früchte 芝麻", "Müsli Früchte 芝麻"),
            ("Mu\u0308sli", "M\u00fcsli"),
            ("x" * 250, "x" * 150),
        ):
            with self.subTest(raw):
                self.assertEqual(product_of(OATS | {"product_name": raw})["name"], clean)
        self.assert_left_out({"product_name": " \x00 "}, "no name")

    def test_unit_follows_from_the_package_and_then_the_serving(self):
        for quantity, serving, unit in (
            ("1,5 L", "", "ml"),
            ("6 x 33cl", "", "ml"),
            ("16 fl oz", "", "ml"),
            ("15 oz", "", "g"),
            ("500g", "250 ml", "g"),
            ("750 ml", "15 g", "ml"),
            ("", "1 cup (240 mL)", "ml"),
            ("6 pieces", "", "g"),
            ("", "", "g"),
        ):
            with self.subTest(quantity=quantity, serving=serving):
                self.assertEqual(product_of(OATS | {"quantity": quantity, "serving_size": serving})["unit"], unit)

    def test_takes_only_countries_open_food_facts_knows(self):
        for tags, countries in (
            ("en:france", ["france"]),
            ("en:Algérie,fr:en-fr,en:czech-republic,ca:catalunya", ["czech-republic"]),
        ):
            with self.subTest(tags):
                self.assertEqual(product_of(OATS | {"countries_tags": tags})["countries"], countries)
        self.assertNotIn("countries", product_of(OATS | {"countries_tags": "en:Algérie"}))

    def test_leaves_out_an_unlikely_package_size(self):
        for size in ("0", "-5", "100001", "many"):
            with self.subTest(size):
                self.assertNotIn("packageSize", product_of(OATS | {"product_quantity": size}))

    def test_a_serving_that_is_counted_becomes_one_of_it(self):
        for text, quantity, kind, size in (
            ("2 cookies (28 g)", "28", "piece", 14),
            ("30g (3 Kekse)", "30", "piece", 10),
            ("3 thin slices (25 g)", "25", "slice", 8.3),
            ("1 Scheibe (100 g)", "100", "slice", 100),
            ("1 bar (28 g)", "28.000000000000004", "bar", 28),
            ("1 tranche de 40g", "40", "slice", 40),
            ("1/2 slice (20 g)", "20", "portion", 20),
            ("1.5 bars (60 g)", "60", "portion", 60),
            ("1 barrel (60 g)", "60", "portion", 60),
            ("1 cup (240 g)", "240", "portion", 240),
            ("2 cooked pancakes (80 g)", "80", "piece", 40),
            ("30 g bar", "30", "portion", 30),
            ("30g Riegel", "30", "portion", 30),
            ("50 gram slice", "50", "portion", 50),
            ("1 x 30 g bar", "30", "portion", 30),
            ("1 cup crackers (30 g)", "30", "portion", 30),
            ("1 half bagel (45 g)", "45", "portion", 45),
            ("4 inch waffle (35 g)", "35", "portion", 35),
        ):
            with self.subTest(text):
                product = product_of(OATS | {"serving_size": text, "serving_quantity": quantity})
                self.assertEqual((product["servingKind"], product["servingSize"]), (kind, size))

    def test_leaves_out_a_serving_in_the_other_unit(self):
        for quantity, text in (("500 g", "1 cup (240 ml)"), ("750 ml", "1 slice (15 g)")):
            with self.subTest(text):
                product = product_of(OATS | {"quantity": quantity, "serving_size": text, "serving_quantity": "15"})
                self.assertNotIn("servingSize", product)
        both = product_of(OATS | {"serving_size": "1 cup (240 ml, 250 g)", "serving_quantity": "250"})
        self.assertEqual(both["servingSize"], 250)

    def test_leaves_out_a_serving_that_says_nothing_new(self):
        for quantity in ("", "0", "-5", "100", "500", "750", "many", "0.01"):
            with self.subTest(quantity):
                product = product_of(OATS | {"serving_size": f"{quantity} g", "serving_quantity": quantity})
                self.assertTrue(product.keys().isdisjoint({"servingKind", "servingSize"}))
        self.assertNotIn("servingSize", product_of(OATS | {"product_quantity": "", "serving_quantity": "1500"}))

    def assert_left_out(self, change, reason):
        with self.assertRaises(LeftOut) as raised:
            product_of(OATS | change)
        self.assertEqual(str(raised.exception), reason)
