import contextlib
import importlib.util
import io
import json
import re
import unittest
from fractions import Fraction
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "skills/crochet/scripts/crochet.py"
spec = importlib.util.spec_from_file_location("crochet", SCRIPT)
crochet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crochet)


def run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = crochet.main(list(args))
    assert code == 0, code
    return json.loads(out.getvalue())


class NumberTest(unittest.TestCase):
    def test_number_accepts_decimal_comma(self):
        self.assertEqual(crochet.number("3,5"), Fraction(7, 2))

    def test_number_rejects_ambiguous_or_invalid(self):
        for text in ("1,500", "abc", "nan", "inf", ""):
            with self.subTest(text=text), self.assertRaises(ValueError):
                crochet.number(text)


class SizeTest(unittest.TestCase):
    def test_gauge(self):
        r = crochet.gauge("dc", 14, 10, 8, 10)
        self.assertEqual((r["stitches_per_10cm"], r["rows_per_10cm"], r["stitch"]), (14, 8, "dc"))

    def test_gauge_without_rows(self):
        self.assertIsNone(crochet.gauge("sc", 14, 10)["rows_per_10cm"])

    def test_never_rounds_to_zero(self):
        self.assertEqual(crochet.count("sc", 1, 30, multiple=12)["count"], 12)

    def test_resize(self):
        r = crochet.resize("sc", 140, 14, 16, multiple=4)
        self.assertEqual((r["count"], r["pattern_cm"], r["unchanged_cm"]), (160, 100, Fraction(175, 2)))

    def test_stitch_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            crochet.main(["gauge", "--terms", "us", "--stitches", "14", "--width", "10"])

    def test_cli_inches(self):  # 24 over 5 in
        out = run_cli("gauge", "--terms", "us", "--stitch", "sc", "--stitches", "24", "--width", "5", "--unit", "in")
        self.assertEqual(out["result"]["stitches_per_10cm"], 18.9)
        self.assertIn("UK", out["notes"][0])


class SpreadTest(unittest.TestCase):
    def test_increase_uses_one_stitch(self):
        r = crochet.spread("sc", 126, 18, "increase", flat=False)
        self.assertEqual(r["instruction"], "[6 sc, 2 sc in next] × 18")
        self.assertEqual(r["final"], 144)

    def test_decrease(self):
        r = crochet.spread("sc", 36, 6, "decrease", flat=False)
        self.assertEqual((r["instruction"], r["final"]), ("[4 sc, sc2tog] × 6", 30))

    def test_flat_keeps_edges_plain(self):
        r = crochet.spread("hdc", 40, 3, "decrease", flat=True)
        self.assertEqual(r["instruction"], "8 hdc, hdc2tog, [9 hdc, hdc2tog] × 2, 8 hdc")

    def test_too_many_changes_suggests_more_rows(self):
        with self.assertRaisesRegex(ValueError, "more than one"):
            crochet.spread("sc", 10, 11, "increase", flat=False)

    def test_always_adds_up(self):
        for stitches in range(20, 150):
            for changes in range(1, stitches // 4):
                for kind, used, made in (("decrease", 2, 1), ("increase", 1, 2)):
                    for flat in (True, False):
                        r = crochet.spread("sc", stitches, changes, kind, flat)
                        self.assertEqual(sum(r["gaps"]) + used * changes, stitches)
                        self.assertEqual(sum(r["gaps"]) + made * changes, r["final"])


class ShapeTest(unittest.TestCase):
    def test_circle(self):
        r = crochet.circle("sc", 6)
        self.assertEqual((r["total"], r["instruction"]), (36, "[4 sc, 2 sc in next] × 6"))
        self.assertEqual(crochet.circle("sc", 2)["instruction"], "[2 sc in next] × 6")
        self.assertEqual(crochet.circle("dc", 5)["total"], 60)
        r = crochet.circle("hdc", 1)
        self.assertEqual((r["total"], r["instruction"]), (8, "8 hdc into the ring"))

    def test_circle_has_no_rule_for_treble(self):
        with self.assertRaises(ValueError):
            crochet.circle("tr", 3)

    def test_uk_only_name_is_explained(self):
        with self.assertRaisesRegex(ValueError, "US"):
            crochet.circle("htr", 3)

    def test_ball(self):
        r = crochet.ball(4)
        self.assertEqual(r["increase_counts"], [6, 12, 18, 24])
        self.assertEqual(r["decrease_counts"], [18, 12, 6])
        self.assertEqual(
            r["decrease_instructions"],
            ["[2 sc, sc2tog] × 6", "[1 sc, sc2tog] × 6", "[sc2tog] × 6"],
        )

    def test_squares(self):
        r = crochet.squares(125, 175, 15, 15, 12)
        self.assertEqual((r["across"], r["down"], r["total"], r["grams"]), (9, 12, 108, 1296))
        self.assertEqual((r["width_cm"], r["length_cm"]), (135, 180))
        self.assertIsNone(crochet.squares(125, 175, 15, 15)["grams"])

    def test_cli(self):
        self.assertEqual(run_cli("circle", "--terms", "us", "--stitch", "sc", "--round", "6")["result"]["total"], 36)
        self.assertEqual(run_cli("ball", "--terms", "us", "--increase-rounds", "4")["result"]["increase_counts"][-1], 24)
        out = run_cli("squares", "--width", "125", "--length", "175", "--square-width", "15", "--square-length", "15")
        self.assertEqual(out["result"]["total"], 108)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(crochet.main(["circle", "--terms", "us", "--stitch", "htr", "--round", "3"]), 2)


class EdgeCasesTest(unittest.TestCase):
    def test_uk_terms_in_and_out(self):
        r = run_cli("circle", "--terms", "uk", "--stitch", "tr", "--round", "3")["result"]
        self.assertEqual((r["stitch"], r["total"], r["instruction"]), ("tr", 36, "[1 tr, 2 tr in next] × 12"))
        r = run_cli("spread", "--terms", "uk", "--stitch", "dc", "--stitches", "36", "--changes", "6", "--kind", "decrease", "--round")["result"]
        self.assertEqual(r["instruction"], "[4 dc, dc2tog] × 6")
        r = run_cli("ball", "--terms", "uk", "--increase-rounds", "3")["result"]
        self.assertEqual(r["increase_instructions"], ["6 dc into the ring", "[2 dc in next] × 6", "[1 dc, 2 dc in next] × 6"])

    def test_us_terms_unchanged(self):
        r = run_cli("circle", "--terms", "us", "--stitch", "dc", "--round", "3")
        self.assertEqual(r["result"]["instruction"], "[1 dc, 2 dc in next] × 12")
        self.assertIn("UK: tr", r["notes"][0])

    def test_terms_are_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            crochet.main(["circle", "--stitch", "dc", "--round", "3"])

    def test_us_name_with_uk_terms_is_refused(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(crochet.main(["circle", "--terms", "uk", "--stitch", "sc", "--round", "3"]), 2)
        self.assertIn("UK", err.getvalue())

    def test_units_and_ease(self):
        out = run_cli("count", "--terms", "us", "--stitch", "sc", "--size", "40in", "--gauge", "20/4in", "--ease", "-2in")
        self.assertEqual(out["result"]["count"], 190)
        out = run_cli("gauge", "--terms", "us", "--stitch", "sc", "--stitches", "14", "--width", "4in")
        self.assertEqual(out["result"]["stitches_per_4in"], 14)
        with self.assertRaises(ValueError):
            crochet.number("1.500")


if __name__ == "__main__":
    unittest.main()
