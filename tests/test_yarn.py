import contextlib
import importlib.util
import io
import json
import unittest
from fractions import Fraction
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "skills/yarn/scripts/yarn.py"
spec = importlib.util.spec_from_file_location("yarn", SCRIPT)
yarn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(yarn)


def run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = yarn.main(list(args))
    assert code == 0, code
    return json.loads(out.getvalue())


class NumberTest(unittest.TestCase):
    def test_number_accepts_decimal_comma(self):
        self.assertEqual(yarn.number("3,5"), Fraction(7, 2))

    def test_number_rejects_ambiguous_or_invalid(self):
        for text in ("1,500", "abc", "nan", "inf", ""):
            with self.subTest(text=text), self.assertRaises(ValueError):
                yarn.number(text)


class AmountTest(unittest.TestCase):
    def test_amount(self):
        r = yarn.amount(400, 120, 50)
        self.assertEqual((r["metres"], r["skeins"], r["grams_to_buy"]), (1056, 9, 450))
        self.assertEqual(yarn.amount(350, 210, 50, 8)["skeins"], 8)

    def test_substitute(self):
        self.assertEqual(yarn.substitute(400, 120, 50, 175, 50)["skeins"], 7)
        r = yarn.substitute(600, 100, 50, 150, 75)
        self.assertEqual((r["skeins"], r["grams_to_buy"]), (9, 675))

    def test_no_extra_skein_from_float_error(self):  # floats give 12
        self.assertEqual(yarn.substitute(500, 150, 50, 150, 50)["skeins"], 11)

    def test_rejects_bad_input(self):
        for args in ((0, 120, 50), (400, 0, 50), (400, 120, 0), (400, 120, 50, -5)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                yarn.amount(*args)

    def test_from_swatch(self):  # 10 g per 400 cm2 over 12,000 cm2
        r = yarn.from_swatch("knitting", 10, 400, 12000, 200, 50)
        self.assertEqual((r["grams"], r["skeins"], r["metres"]), (330, 7, 1320))

    def test_from_swatch_needs_craft(self):
        with self.assertRaises(ValueError):
            yarn.from_swatch("", 10, 400, 12000, 200, 50)


class CompareTest(unittest.TestCase):
    def test_compare(self):
        self.assertEqual(yarn.compare(210, 50)["m_per_100g"], 420)
        r = yarn.compare(210, 50, 79)
        self.assertEqual(round(float(r["price_per_100m"]), 2), 37.62)
        self.assertEqual(r["price_per_100g"], 158)

    def test_strands(self):
        self.assertEqual(yarn.strands([400, 400])["combined_m_per_100g"], 200)
        self.assertEqual(yarn.strands([300, 600])["combined_m_per_100g"], 200)
        with self.assertRaises(ValueError):
            yarn.strands([400])


class StripesTest(unittest.TestCase):
    def test_stripes(self):
        for seed in range(50):
            s = yarn.stripes(64, 4, 2, 8, seed)["stripes"]
            self.assertEqual(sum(rows for _, rows in s), 64)
            self.assertTrue(all(a[0] != b[0] for a, b in zip(s, s[1:])))
            self.assertTrue(all(2 <= rows <= 8 for _, rows in s[:-1]))
        self.assertEqual(yarn.stripes(64, 4, 2, 8, 1), yarn.stripes(64, 4, 2, 8, 1))

    def test_stripes_reject_bad_input(self):
        for args in ((64, 1, 2, 8, 1), (64, 4, 8, 2, 1), (0, 4, 2, 8, 1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                yarn.stripes(*args)


class CliTest(unittest.TestCase):
    def test_yards_and_ounces(self):  # 100 yd / 50 g = 91.44 m
        out = run_cli("compare", "--skein-length", "100", "--length-unit", "yd", "--skein-weight", "50")
        self.assertEqual(out["result"]["m_per_100g"], 182.88)
        out = run_cli("amount", "--weight", "10", "--weight-unit", "oz", "--skein-length", "100", "--skein-weight", "1")
        self.assertEqual(out["result"]["skeins"], 11)

    def test_length_given_in_pattern(self):  # patterns often state metres, not grams
        out = run_cli("amount", "--length", "960", "--skein-length", "120", "--skein-weight", "50")
        self.assertEqual((out["result"]["metres"], out["result"]["skeins"]), (1056, 9))

    def test_strands_multiply_length(self):
        out = run_cli("amount", "--length", "500", "--strands", "2", "--skein-length", "200", "--skein-weight", "50")
        self.assertEqual((out["result"]["metres"], out["result"]["skeins"]), (1100, 6))

    def test_allowance_is_always_shown(self):
        out = run_cli("amount", "--weight", "400", "--skein-length", "120", "--skein-weight", "50")
        self.assertIn("10%", out["notes"][0])

    def test_total_cost(self):  # Garnkalkyl's example: 1,050 m, 210 m skeins, 79 each
        out = run_cli("amount", "--length", "1050", "--skein-length", "210", "--skein-weight", "50", "--allowance", "0", "--price", "79")
        self.assertEqual((out["result"]["skeins"], out["result"]["cost"]), (5, 395))
        out = run_cli("substitute", "--weight", "400", "--old-length", "120", "--old-weight", "50", "--new-length", "175", "--new-weight", "50", "--price", "4,5")
        self.assertEqual(out["result"]["cost"], 31.5)

    def test_other_commands(self):
        out = run_cli("substitute", "--weight", "400", "--old-length", "120", "--old-weight", "50", "--new-length", "175", "--new-weight", "50")
        self.assertEqual(out["result"]["skeins"], 7)
        out = run_cli("from-swatch", "--craft", "crochet", "--swatch-weight", "10", "--swatch-width", "20", "--swatch-height", "20",
                      "--project-area", "12000", "--skein-length", "200", "--skein-weight", "50")
        self.assertEqual(out["result"]["skeins"], 7)
        self.assertEqual(run_cli("strands", "--m-per-100g", "400", "400")["result"]["combined_m_per_100g"], 200)
        self.assertEqual(sum(r for _, r in run_cli("stripes", "--rows", "64", "--colours", "4", "--narrowest", "2", "--widest", "8")["result"]["stripes"]), 64)

    def test_from_swatch_requires_craft(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            yarn.main(["from-swatch", "--swatch-weight", "10"])


class EdgeCasesTest(unittest.TestCase):
    def test_each_value_carries_its_own_unit(self):
        out = run_cli("substitute", "--weight", "14oz", "--old-length", "220yd", "--old-weight", "100g", "--new-length", "220yd", "--new-weight", "100g")
        self.assertEqual(out["result"]["skeins"], 5)
        out = run_cli("amount", "--length", "1000yd", "--skein-length", "200", "--skein-weight", "50")
        self.assertEqual((out["result"]["metres"], out["result"]["skeins"]), (1005.84, 6))

    def test_wrong_unit_is_refused(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(yarn.main(["compare", "--skein-length", "200g", "--skein-weight", "50"]), 2)
        self.assertIn("m or yd", err.getvalue())

    def test_dot_thousands_is_ambiguous(self):
        with self.assertRaises(ValueError):
            yarn.number("1.500")

    def test_strands_assumption_is_stated(self):
        out = run_cli("amount", "--weight", "400", "--strands", "2", "--skein-length", "120", "--skein-weight", "50")
        self.assertIn("single strand", " ".join(out["notes"]))

    def test_held_triple(self):
        out = run_cli("strands", "--m-per-100g", "400", "400", "400")
        self.assertEqual(out["result"]["combined_m_per_100g"], 133.33)
        out = run_cli("amount", "--length", "300", "--strands", "3", "--skein-length", "400", "--skein-weight", "100")
        self.assertEqual((out["result"]["metres"], out["result"]["skeins"]), (990, 3))

    def test_negative_swatch_sides(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(yarn.main(["from-swatch", "--craft", "knitting", "--swatch-weight", "10", "--swatch-width=-20", "--swatch-height=-20",
                                        "--project-area", "12000", "--skein-length", "200", "--skein-weight", "50"]), 2)

    def test_unused_stripe_colours_are_named(self):
        out = run_cli("stripes", "--rows", "40", "--colours", "5", "--narrowest", "2", "--widest", "8", "--seed", "1")
        self.assertIn("C", out["notes"][-1])


if __name__ == "__main__":
    unittest.main()
