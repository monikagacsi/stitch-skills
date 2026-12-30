#!/usr/bin/env python3
"""Exact crochet calculations. Prints JSON. Crochet only.

Functions use US stitch names. The command line takes and prints US or UK names (--terms).
"""
import argparse
import ast
import itertools
import json
import math
import operator
import re
import sys
from fractions import Fraction

CM = {"cm": Fraction(1), "in": Fraction(254, 100)}
UK_NAMES = {"sc": "dc", "hdc": "htr", "dc": "tr", "tr": "dtr"}
CIRCLE_BASE = {"sc": 6, "hdc": 8, "dc": 12}
STARTING_POINT = "A common starting rule: if the edge ripples use fewer increases, if it cups use more."


def number(text):
    """Read a plain number; accepts a decimal comma (3,5)."""
    text = text.strip()
    if re.fullmatch(r"-?(\d+,\d{3}|[1-9]\d{0,2}\.\d{3})", text):
        raise ValueError(
            f"'{text}' is ambiguous: write thousands without a separator, or round to 2 decimals"
        )
    text = text.replace(",", ".")
    if not re.fullmatch(r"-?(\d+(\.\d+)?|\.\d+)", text):
        raise ValueError(f"'{text}' is not a number")
    return Fraction(text)


def measure(text, units, default):
    """Read a value that may carry its own unit, such as 20in or 14oz."""
    value, unit = re.fullmatch(r"(.*?)\s*([a-z]*)", text.strip().lower()).groups()
    unit = unit or default
    if unit not in units:
        raise ValueError(f"'{text}': use {' or '.join(units)}")
    return number(value) * units[unit]


def length(text, unit):
    return measure(text, CM, unit)


def per_10cm(text, basis):
    """Read a gauge that may carry its own basis, such as 20/4in or 20/10cm."""
    value, _, own = text.partition("/")
    basis = own.strip().replace(" ", "").lower() or basis
    if basis not in ("10cm", "4in"):
        raise ValueError(f"'{text}': give gauge per 10cm or per 4in")
    return number(value) / (4 * CM["in"]) * 10 if basis == "4in" else number(value)


def ease_percent(text, size_cm):
    """Percent by default; a length such as 5cm or 2in becomes a percentage of the size."""
    if re.search(r"[a-z]\s*$", text.lower()):
        return length(text, "cm") / size_cm * 100
    return number(text.rstrip("% "))


def repeat_notes(result, target_cm):
    if abs(result["actual_cm"] - target_cm) * 10 > target_cm:
        return ["The repeat makes this more than 10% off the size you wanted: check the repeat or adjust the pattern."]
    return []


def positive(name, value):
    if value <= 0:
        raise ValueError(f"{name} must be more than zero")


def whole(name, value):
    if Fraction(value).denominator != 1:
        raise ValueError(f"{name} must be a whole number")
    return int(value)


def check_stitch(stitch):
    if stitch not in UK_NAMES:
        raise ValueError(f"'{stitch}' isn't a supported US stitch name: use {', '.join(UK_NAMES)} (US terms)")


def gauge(stitch, stitches, width_cm, rows=None, height_cm=None):
    check_stitch(stitch)
    positive("stitches", stitches)
    positive("width", width_cm)
    if (rows is None) != (height_cm is None):
        raise ValueError("give both rows and height, or neither")
    rows_per_10cm = None
    if rows is not None:
        positive("rows", rows)
        positive("height", height_cm)
        rows_per_10cm = Fraction(rows) / height_cm * 10
    return {
        "stitch": stitch,
        "stitches_per_10cm": Fraction(stitches) / width_cm * 10,
        "rows_per_10cm": rows_per_10cm,
        "stitches_per_4in": Fraction(stitches) / width_cm * 4 * CM["in"],
        "rows_per_4in": None if rows is None else rows_per_10cm / 10 * 4 * CM["in"],
    }


def nearest(value, multiple=1, plus=0):
    """Nearest 'multiple of N + plus'; ties go up, never below one repeat."""
    positive("repeat", multiple)
    if plus < 0:
        raise ValueError("extra edge stitches can't be negative")
    repeats = math.floor(Fraction(value - plus) / multiple + Fraction(1, 2))
    return max(repeats, 1) * multiple + plus


def count(stitch, size_cm, per_10cm, ease_pct=0, multiple=1, plus=0):
    check_stitch(stitch)
    positive("size", size_cm)
    positive("gauge", per_10cm)
    if ease_pct <= -100:
        raise ValueError("ease must be more than -100%")
    target = size_cm * (1 + Fraction(ease_pct) / 100)
    total = nearest(target * per_10cm / 10, multiple, plus)
    return {
        "stitch": stitch,
        "count": total,
        "target_cm": target,
        "actual_cm": Fraction(total * 10) / per_10cm,
    }


def resize(stitch, stitches, pattern_per_10cm, your_per_10cm, multiple=1, plus=0):
    positive("stitches", stitches)
    positive("pattern gauge", pattern_per_10cm)
    positive("your gauge", your_per_10cm)
    pattern_cm = Fraction(stitches * 10) / pattern_per_10cm
    fitted = count(stitch, pattern_cm, your_per_10cm, 0, multiple, plus)
    return {
        "stitch": stitch,
        "count": fitted["count"],
        "pattern_cm": pattern_cm,
        "unchanged_cm": Fraction(stitches * 10) / your_per_10cm,
        "actual_cm": fitted["actual_cm"],
    }


def gaps(total, parts, centre=False):
    """Split total into parts that differ by at most 1; larger ones first, or in the middle."""
    base, extra = divmod(total, parts)
    start = (parts - extra) // 2 if centre else 0
    return [base + (start <= i < start + extra) for i in range(parts)]


def spread(stitch, stitches, changes, kind, flat):
    check_stitch(stitch)
    positive("stitches", stitches)
    positive("number of changes", changes)
    uses, step = {
        "decrease": (2, f"{stitch}2tog"),
        "increase": (1, f"2 {stitch} in next"),
    }[kind]
    if kind == "decrease" and changes >= stitches:
        raise ValueError(f"{changes} decreases would leave no stitches")
    plain = stitches - uses * changes
    if plain < (changes + 1 if flat else 0):
        raise ValueError(
            f"{changes} {kind}s don't fit evenly in {stitches} stitches: spread them over more than one row or round"
        )
    sizes = gaps(plain, changes + 1 if flat else changes, centre=flat)
    text = []
    for size, run in itertools.groupby(sizes[:changes]):
        times = len(list(run))
        body = f"{size} {stitch}, {step}" if size else step
        text.append(f"[{body}] × {times}" if times > 1 else body)
    if flat:
        text.append(f"{sizes[-1]} {stitch}")
    return {
        "stitch": stitch,
        "instruction": ", ".join(text),
        "gaps": sizes,
        "final": stitches + (changes if kind == "increase" else -changes),
    }


def circle(stitch, round_no):
    check_stitch(stitch)
    if stitch not in CIRCLE_BASE:
        raise ValueError(f"there is no common flat-circle rule for {stitch} here: follow the pattern")
    positive("round", round_no)
    base = CIRCLE_BASE[stitch]
    if round_no == 1:
        instruction = f"{base} {stitch} into the ring"
    else:
        instruction = spread(stitch, base * (round_no - 1), base, "increase", False)["instruction"]
    return {"stitch": stitch, "total": base * round_no, "instruction": instruction}


def ball(increase_rounds):
    if increase_rounds < 2:
        raise ValueError("a ball needs at least 2 increase rounds")
    counts = [6 * n for n in range(1, increase_rounds + 1)]
    return {
        "stitch": "sc",
        "increase_counts": counts,
        "increase_instructions": [circle("sc", n)["instruction"] for n in range(1, increase_rounds + 1)],
        "decrease_counts": counts[-2::-1],
        "decrease_instructions": [
            spread("sc", n, 6, "decrease", False)["instruction"] for n in counts[:0:-1]
        ],
    }


def squares(width_cm, length_cm, square_w_cm, square_h_cm, square_grams=None):
    for name, value in (
        ("width", width_cm),
        ("length", length_cm),
        ("square width", square_w_cm),
        ("square length", square_h_cm),
    ):
        positive(name, value)
    if square_grams is not None:
        positive("square weight", square_grams)
    across = math.ceil(Fraction(width_cm) / square_w_cm)
    down = math.ceil(Fraction(length_cm) / square_h_cm)
    return {
        "across": across,
        "down": down,
        "total": across * down,
        "width_cm": across * square_w_cm,
        "length_cm": down * square_h_cm,
        "grams": None if square_grams is None else across * down * square_grams,
    }


def inputs(args):
    return {k: v for k, v in vars(args).items() if k not in ("run", "command") and v is not None}


def cmd_gauge(args):
    result = gauge(
        args.stitch,
        number(args.stitches),
        length(args.width, args.unit),
        None if args.rows is None else number(args.rows),
        None if args.height is None else length(args.height, args.unit),
    )
    notes = []
    if result["rows_per_10cm"] is None:
        notes.append("Row gauge is missing: count rows too if the pattern gives lengths in rows.")
    return result, "count / measured length in cm * 10 (1 in = 2.54 cm)", notes


def cmd_count(args):
    size = length(args.size, args.unit)
    positive("size", size)
    result = count(
        args.stitch,
        size,
        per_10cm(args.gauge, args.gauge_per),
        ease_percent(args.ease, size),
        whole("repeat", number(args.multiple)),
        whole("extra edge stitches", number(args.plus)),
    )
    return (
        result,
        "size in cm * (1 + ease / 100) * gauge per 10 cm / 10, rounded to the repeat",
        repeat_notes(result, result["target_cm"])
        + ["This is worked stitches or rows, not the foundation chain: follow the pattern for turning chains."],
    )


def cmd_resize(args):
    result = resize(
        args.stitch,
        whole("stitches", number(args.stitches)),
        per_10cm(args.pattern_gauge, args.gauge_per),
        per_10cm(args.your_gauge, args.gauge_per),
        whole("repeat", number(args.multiple)),
        whole("extra edge stitches", number(args.plus)),
    )
    return (
        result,
        "pattern stitches / pattern gauge * your gauge, rounded to the repeat",
        repeat_notes(result, result["pattern_cm"])
        + [
            "This matches the width only. Recalculate lengths, row counts and shaping separately.",
            "This is worked stitches, not the foundation chain: follow the pattern for turning chains.",
        ],
    )


def cmd_spread(args):
    result = spread(
        args.stitch,
        whole("stitches", number(args.stitches)),
        whole("number of changes", number(args.changes)),
        args.kind,
        args.flat,
    )
    return (
        result,
        "plain stitches shared as evenly as possible; an increase uses 1 stitch, a decrease uses 2",
        ["Count turning chains only if the pattern counts them as stitches."],
    )


def cmd_circle(args):
    return (
        circle(args.stitch, whole("round", number(args.round))),
        "stitches in round 1 (sc 6, hdc 8, dc 12) * round number",
        [STARTING_POINT, "Move the increases from round to round to avoid corners."],
    )


def cmd_ball(args):
    return (
        ball(whole("increase rounds", number(args.increase_rounds))),
        "6 more sc each round, then the same counts in reverse",
        ["Work the even rounds in the middle as the pattern says; they set how tall the ball is."],
    )


def cmd_squares(args):
    return (
        squares(
            length(args.width, args.unit),
            length(args.length, args.unit),
            length(args.square_width, args.unit),
            length(args.square_length, args.unit),
            None if args.square_grams is None else number(args.square_grams),
        ),
        "each direction rounded up to whole squares, then multiplied",
        ["Add yarn for joining, the border and a swatch."],
    )


OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def plain_sum(text):
    """Work out + - * / and brackets exactly. Reads the text as syntax and never runs it."""

    def work_out(node):
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATIONS:
            return OPERATIONS[type(node.op)](work_out(node.left), work_out(node.right))
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return number(ast.get_source_segment(text, node))
        raise ValueError("use only numbers, + - * / and brackets, with no thousands separators")

    text = text.strip()
    if len(text) > 200:
        raise ValueError("that sum is too long: split it up")
    try:
        return work_out(ast.parse(text, mode="eval").body)
    except SyntaxError:
        raise ValueError(f"'{text}' isn't a complete sum") from None
    except ZeroDivisionError:
        raise ValueError("can't divide by zero") from None


def cmd_sum(args):
    return {"answer": plain_sum(args.sum)}, args.sum, []


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, run, text, *required, stitch=True):
        p = commands.add_parser(name, help=text)
        if name != "squares":
            p.add_argument("--terms", choices=("us", "uk"), required=True, help="which stitch names to use")
        if stitch:
            p.add_argument("--stitch", required=True, help="US: sc, hdc, dc, tr. UK: dc, htr, tr, dtr")
        for option in required:
            p.add_argument(f"--{option}", required=True)
        p.set_defaults(run=run)
        return p

    def add_unit(p):
        p.add_argument("--unit", choices=("cm", "in"), default="cm")

    def add_repeat(p):
        p.add_argument("--gauge-per", choices=("10cm", "4in"), default="10cm")
        p.add_argument("--multiple", default="1", help="stitch repeat")
        p.add_argument("--plus", default="0", help="extra stitches, as in 'multiple of 6 + 1'")

    p = commands.add_parser("sum", help="a plain sum, such as '40 * 300'")
    p.add_argument("sum")
    p.set_defaults(run=cmd_sum)
    p = add("gauge", cmd_gauge, "stitches and rows per 10 cm from a swatch", "stitches", "width")
    p.add_argument("--rows")
    p.add_argument("--height")
    add_unit(p)
    p = add("count", cmd_count, "stitches or rows for a finished size", "size", "gauge")
    p.add_argument("--ease", default="0", help="percent, or a length such as 5cm or 2in; negative for a snug fit")
    add_unit(p)
    add_repeat(p)
    p = add("resize", cmd_resize, "pattern stitch count at your own gauge", "stitches", "pattern-gauge", "your-gauge")
    add_repeat(p)
    p = add("spread", cmd_spread, "space increases or decreases evenly", "stitches", "changes")
    p.add_argument("--kind", choices=("increase", "decrease"), required=True)
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--flat", action="store_true")
    how.add_argument("--round", action="store_true")
    add("circle", cmd_circle, "one round of a flat circle", "round")
    add("ball", cmd_ball, "single crochet ball", "increase-rounds", stitch=False)
    p = add("squares", cmd_squares, "squares for a blanket", "width", "length", "square-width", "square-length", stitch=False)
    p.add_argument("--square-grams")
    add_unit(p)
    return parser


def to_uk(value, us_name):
    """Rewrite one US stitch name as UK in names and written instructions."""
    if isinstance(value, str):
        return re.sub(rf"\b{us_name}(?=2tog|\b)", UK_NAMES[us_name], value)
    if isinstance(value, list):
        return [to_uk(item, us_name) for item in value]
    return value


def glue_negatives(argv):
    """Join '--ease -7,5' into '--ease=-7,5'; older argparse reads the value as an option."""
    glued = []
    for item in argv:
        if re.match(r"-[\d.]", item) and glued and re.fullmatch(r"--[a-z0-9-]+", glued[-1]):
            glued[-1] += "=" + item
        else:
            glued.append(item)
    return glued


def main(argv=None):
    args = build_parser().parse_args(glue_negatives(sys.argv[1:] if argv is None else argv))
    shown = inputs(args)
    uk = getattr(args, "terms", None) == "uk"
    try:
        if uk and hasattr(args, "stitch"):
            us_names = {theirs: ours for ours, theirs in UK_NAMES.items()}
            if args.stitch not in us_names:
                raise ValueError(f"'{args.stitch}' isn't a supported UK stitch name: use {', '.join(us_names)} (UK terms)")
            args.stitch = us_names[args.stitch]
        result, formula, notes = args.run(args)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    stitch = result.get("stitch")
    if stitch:
        if uk:
            notes = [f"Stitch: {UK_NAMES[stitch]} (US: {stitch}). Written in UK terms."] + notes
            result = {key: to_uk(value, stitch) for key, value in result.items()}
        else:
            notes = [f"Stitch: {stitch} (UK: {UK_NAMES[stitch]}). Written in US terms."] + notes
    output = {"inputs": shown, "result": result, "formula": formula, "notes": notes}
    output["signature"] = f"🧶 Calculated with Stitch Skills (crochet: {args.command})"
    print(json.dumps(output, default=lambda value: round(float(value), 2), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
