import contextlib
import importlib.util
import io
import json
import re
import unittest
from fractions import Fraction
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "skills/knitting/scripts/knit.py"
spec = importlib.util.spec_from_file_location("knit", SCRIPT)
knit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(knit)


def run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = knit.main(list(args))
    assert code == 0, code
    return json.loads(out.getvalue())


class NumberTest(unittest.TestCase):
    def test_number_accepts_decimal_comma(self):
        self.assertEqual(knit.number("3,5"), Fraction(7, 2))

    def test_number_rejects_ambiguous_or_invalid(self):
        for text in ("1,500", "abc", "nan", "inf", "", "1/2", "1e3"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                knit.number(text)


class GaugeTest(unittest.TestCase):
    def test_gauge_example(self):
        self.assertEqual(knit.gauge(17, 8)["stitches_per_10cm"], Fraction(85, 4))

    def test_gauge_with_rows(self):
        self.assertEqual(knit.gauge(17, 8, 24, 8)["rows_per_10cm"], 30)

    def test_gauge_without_rows(self):
        self.assertIsNone(knit.gauge(17, 8)["rows_per_10cm"])

    def test_gauge_rejects_zero_width(self):
        with self.assertRaises(ValueError):
            knit.gauge(17, 0)

    def test_gauge_rejects_rows_without_height(self):
        with self.assertRaises(ValueError):
            knit.gauge(17, 8, rows=24)

    def test_cli_inches(self):  # 24 stitches over 5 in
        out = run_cli("gauge", "--stitches", "24", "--width", "5", "--unit", "in")
        self.assertEqual(out["result"]["stitches_per_10cm"], 18.9)

    def test_cli_says_row_gauge_is_missing(self):
        out = run_cli("gauge", "--stitches", "17", "--width", "8")
        self.assertIn("Row gauge", out["notes"][0])

    def test_cli_error(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = knit.main(["gauge", "--stitches", "17", "--width", "0"])
        self.assertEqual(code, 2)
        self.assertTrue(err.getvalue().startswith("error: "))


class CountTest(unittest.TestCase):
    def test_count(self):
        self.assertEqual(knit.count(48, Fraction(85, 4))["count"], 102)

    def test_hat_with_negative_ease(self):
        self.assertEqual(knit.count(56, 22, ease_pct=-10, multiple=4)["count"], 112)

    def test_repeat_plus_edge(self):  # 97 and 103 are equally near 100
        self.assertEqual(knit.count(50, 20, multiple=6, plus=1)["count"], 103)

    def test_never_rounds_to_zero(self):
        self.assertEqual(knit.count(1, 30, multiple=12)["count"], 12)

    def test_half_rounds_up(self):
        self.assertEqual(knit.count(1, 25)["count"], 3)

    def test_rejects_impossible_ease_and_repeat(self):
        for bad in ({"ease_pct": -100}, {"multiple": 0}, {"plus": -1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                knit.count(50, 20, **bad)

    def test_resize(self):
        self.assertEqual(knit.resize(192, 20, 23, multiple=4)["count"], 220)
        self.assertEqual(knit.resize(180, 24, 21, multiple=6)["count"], 156)

    def test_resize_reports_unchanged_width(self):
        r = knit.resize(100, 20, 22)
        self.assertEqual(r["pattern_cm"], 50)
        self.assertEqual(round(float(r["unchanged_cm"]), 1), 45.5)

    def test_cli_mixed_units(self):  # 20 in = 50.8 cm
        out = run_cli("count", "--size", "20", "--unit", "in", "--gauge", "20", "--gauge-per", "10cm")
        self.assertEqual(out["result"]["count"], 102)

    def test_cli_negative_ease(self):
        out = run_cli("count", "--size", "56", "--gauge", "22", "--ease", "-10", "--multiple", "4")
        self.assertEqual(out["result"]["count"], 112)

    def test_cli_resize_per_4in(self):
        out = run_cli("resize", "--stitches", "100", "--pattern-gauge", "20", "--your-gauge", "22", "--gauge-per", "4in")
        self.assertEqual(out["result"]["count"], 110)
        self.assertEqual(out["result"]["pattern_cm"], 50.8)

    def test_cli_rejects_part_stitches(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(knit.main(["resize", "--stitches", "10.5", "--pattern-gauge", "20", "--your-gauge", "22"]), 2)


class SpreadTest(unittest.TestCase):
    def test_round_decrease(self):
        r = knit.spread(104, 12, "decrease", flat=False)
        self.assertEqual(r["instruction"], "[k7, k2tog] × 8, [k6, k2tog] × 4")
        self.assertEqual(r["final"], 92)

    def test_round_increase(self):
        r = knit.spread(126, 18, "increase", flat=False)
        self.assertEqual(r["instruction"], "[k7, M1] × 18")
        self.assertEqual(r["final"], 144)

    def test_flat_keeps_edges_plain(self):
        r = knit.spread(40, 3, "decrease", flat=True)
        self.assertEqual(r["instruction"], "k8, k2tog, [k9, k2tog] × 2, k8")

    def test_no_k0(self):
        self.assertEqual(knit.spread(12, 6, "decrease", flat=False)["instruction"], "[k2tog] × 6")

    def test_too_many_changes_suggests_more_rows(self):
        for args in ((10, 8, "decrease", False), (10, 11, "increase", False), (10, 4, "decrease", True)):
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, "more than one"):
                knit.spread(*args)

    def test_always_adds_up(self):
        for stitches in range(20, 200):
            for changes in range(1, stitches // 4):
                for kind, used in (("decrease", 2), ("increase", 0)):
                    for flat in (True, False):
                        r = knit.spread(stitches, changes, kind, flat)
                        self.assertEqual(sum(r["gaps"]) + used * changes, stitches)
                        self.assertEqual(sum(r["gaps"]) + changes, r["final"])
                        self.assertEqual(len(r["gaps"]), changes + flat)
                        self.assertLessEqual(max(r["gaps"]) - min(r["gaps"]), 1)

    def test_written_instruction_adds_up(self):
        for stitches in range(20, 120):
            for changes in range(1, stitches // 4):
                for kind, used in (("decrease", 2), ("increase", 0)):
                    for flat in (True, False):
                        text = knit.spread(stitches, changes, kind, flat)["instruction"]
                        total = made = 0
                        for body, single, times in parts(text):
                            n = int(times or 1)
                            for step in (body or single).split(", "):
                                if step in ("k2tog", "M1"):
                                    total += used * n
                                    made += n
                                else:
                                    total += int(step[1:]) * n
                        self.assertEqual((total, made), (stitches, changes), text)

    def test_cli_needs_flat_or_round(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            knit.main(["spread", "--stitches", "40", "--changes", "4", "--kind", "increase"])


class EdgeCasesTest(unittest.TestCase):
    def error(self, *args):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(knit.main(list(args)), 2)
        return err.getvalue()

    def test_dot_thousands_is_ambiguous(self):
        for text in ("1.500", "12.000"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                knit.number(text)
        self.assertEqual(knit.number("0.125"), Fraction(1, 8))

    def test_gauge_per_4in(self):
        out = run_cli("gauge", "--stitches", "22", "--width", "4in", "--rows", "30", "--height", "4in")
        self.assertEqual((out["result"]["stitches_per_4in"], out["result"]["rows_per_4in"]), (22, 30))

    def test_resize_mixes_gauge_bases(self):
        out = run_cli("resize", "--stitches", "200", "--pattern-gauge", "20/4in", "--your-gauge", "22/4in")
        self.assertEqual(out["result"]["count"], 220)
        out = run_cli("resize", "--stitches", "200", "--pattern-gauge", "20/4in", "--your-gauge", "20/10cm")
        self.assertEqual(out["result"]["count"], 203)

    def test_ease_as_length_or_percent(self):
        size = ("count", "--size", "40in", "--gauge", "20/4in")
        self.assertEqual(run_cli(*size, "--ease", "2in")["result"]["count"], 210)
        self.assertEqual(run_cli(*size, "--ease", "-2in")["result"]["count"], 190)
        self.assertEqual(run_cli(*size, "--ease", "2%")["result"]["count"], 204)

    def test_negative_decimal_comma_ease(self):
        out = run_cli("count", "--size", "56", "--gauge", "22", "--ease", "-7,5")
        self.assertEqual(out["result"]["count"], 114)

    def test_wrong_unit_is_refused(self):
        self.assertIn("cm or in", self.error("count", "--size", "40kg", "--gauge", "20"))

    def test_odd_sleeve_gaps_warn_flat_knitters(self):
        self.assertIn("right-side", " ".join(run_cli("sleeve", "--start", "70", "--end", "44", "--rows", "80")["notes"]))
        self.assertNotIn("right-side", " ".join(run_cli("sleeve", "--start", "72", "--end", "44", "--rows", "84")["notes"]))

    def test_cuff_up_sleeve_is_explained(self):
        self.assertIn("cuff-up", self.error("sleeve", "--start", "44", "--end", "72", "--rows", "84"))

    def test_raglan_notes(self):
        notes = " ".join(run_cli("raglan", "--stitches", "41")["notes"])
        self.assertIn("neckline", notes)
        self.assertIn("extra stitch", notes)

    def test_heel_turn_sides_match(self):
        for flap, sides, middle in ((30, 10, 10), (31, 10, 11), (32, 11, 10)):
            with self.subTest(flap=flap):
                r = knit.sock(flap * 2)
                self.assertEqual((r["turn_each_side"], r["turn_middle"]), (sides, middle))

    def test_impossible_decrease(self):
        self.assertIn("no stitches", self.error("spread", "--stitches", "10", "--changes", "10", "--kind", "decrease", "--round"))

    def test_large_repeat_is_flagged(self):
        self.assertIn("repeat", run_cli("count", "--size", "10", "--gauge", "20", "--multiple", "100")["notes"][0])


def parts(text):
    return [
        (m.group(1), m.group(3), m.group(2))
        for m in re.finditer(r"\[([^]]*)\](?: × (\d+))?|([^,\[\] ]+)", text)
    ]


class GarmentTest(unittest.TestCase):
    def test_sleeve(self):
        r = knit.sleeve(72, 44, 84)
        self.assertEqual((r["decrease_rows"], r["gaps"], r["leftover"]), (14, [6] * 14, 0))

    def test_sleeve_uneven_gaps(self):
        self.assertEqual(sorted(knit.sleeve(70, 44, 80)["gaps"]), [6] * 11 + [7] * 2)

    def test_sleeve_odd_difference_is_reported(self):
        self.assertEqual(knit.sleeve(71, 44, 80)["leftover"], 1)

    def test_sleeve_rejects_impossible(self):
        for args in ((44, 72, 80), (44, 44, 80), (72, 44, 10), (45, 44, 80)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                knit.sleeve(*args)

    def test_raglan(self):
        r = knit.raglan(120)
        self.assertEqual((r["front"], r["back"], r["sleeve"], r["raglan"]), (41, 41, 17, 4))
        r = knit.raglan(96, per_line=2)
        self.assertEqual((r["front"], r["back"], r["sleeve"], r["raglan"]), (31, 31, 13, 8))

    def test_raglan_always_adds_up(self):
        for total in range(40, 200):
            r = knit.raglan(total)
            self.assertEqual(r["front"] + r["back"] + 2 * r["sleeve"] + r["raglan"], total)
            self.assertIn(r["back"] - r["front"], (0, 1))

    def test_raglan_rejects_too_few(self):
        with self.assertRaises(ValueError):
            knit.raglan(6)

    def test_sock(self):
        r = knit.sock(64)
        self.assertEqual((r["flap_stitches"], r["flap_rows"], r["turn_each_side"], r["turn_middle"]), (32, 32, 11, 10))
        self.assertEqual((r["pickup_each_side"], r["toe_rounds"], r["toe_stitches"]), (16, 14, 8))

    def test_sock_toe_not_divisible_by_four(self):
        r = knit.sock(66)
        self.assertEqual((r["toe_rounds"], r["toe_stitches"]), (14, 10))

    def test_sock_rejects_odd_or_tiny(self):
        for stitches in (65, 8):
            with self.subTest(stitches=stitches), self.assertRaises(ValueError):
                knit.sock(stitches)

    def test_cli(self):
        self.assertEqual(run_cli("sleeve", "--start", "71", "--end", "44", "--rows", "80")["result"]["plan"], "2 gaps of 7 rows, 11 gaps of 6 rows")
        self.assertIn("1 stitch", run_cli("sleeve", "--start", "71", "--end", "44", "--rows", "80")["notes"][0])
        self.assertEqual(run_cli("raglan", "--stitches", "120")["result"]["sleeve"], 17)
        self.assertEqual(run_cli("sock", "--stitches", "64")["result"]["flap_rows"], 32)


if __name__ == "__main__":
    unittest.main()
