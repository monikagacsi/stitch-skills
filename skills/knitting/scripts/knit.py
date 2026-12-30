#!/usr/bin/env python3
"""Exact knitting calculations. Prints JSON. Knitting only."""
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


def gauge(stitches, width_cm, rows=None, height_cm=None):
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
        "stitches_per_10cm": Fraction(stitches) / width_cm * 10,
        "rows_per_10cm": rows_per_10cm,
        "stitches_per_4in": Fraction(stitches) / width_cm * 4 * CM["in"],
        "rows_per_4in": None if rows is None else rows_per_10cm / 10 * 4 * CM["in"],
    }


def whole(name, value):
    if Fraction(value).denominator != 1:
        raise ValueError(f"{name} must be a whole number")
    return int(value)


def nearest(value, multiple=1, plus=0):
    """Nearest 'multiple of N + plus'; ties go up, never below one repeat."""
    positive("repeat", multiple)
    if plus < 0:
        raise ValueError("extra edge stitches can't be negative")
    repeats = math.floor(Fraction(value - plus) / multiple + Fraction(1, 2))
    return max(repeats, 1) * multiple + plus


def count(size_cm, per_10cm, ease_pct=0, multiple=1, plus=0):
    positive("size", size_cm)
    positive("gauge", per_10cm)
    if ease_pct <= -100:
        raise ValueError("ease must be more than -100%")
    target = size_cm * (1 + Fraction(ease_pct) / 100)
    total = nearest(target * per_10cm / 10, multiple, plus)
    return {"count": total, "target_cm": target, "actual_cm": Fraction(total * 10) / per_10cm}


def resize(stitches, pattern_per_10cm, your_per_10cm, multiple=1, plus=0):
    positive("stitches", stitches)
    positive("pattern gauge", pattern_per_10cm)
    positive("your gauge", your_per_10cm)
    pattern_cm = Fraction(stitches * 10) / pattern_per_10cm
    fitted = count(pattern_cm, your_per_10cm, 0, multiple, plus)
    return {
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


def spread(stitches, changes, kind, flat):
    positive("stitches", stitches)
    positive("number of changes", changes)
    uses, step = {"decrease": (2, "k2tog"), "increase": (0, "M1")}[kind]
    if kind == "decrease" and changes >= stitches:
        raise ValueError(f"{changes} decreases would leave no stitches")
    plain = stitches - uses * changes
    if plain < (changes + 1 if flat else 0) or (kind == "increase" and changes > stitches):
        raise ValueError(
            f"{changes} {kind}s don't fit evenly in {stitches} stitches: spread them over more than one row or round"
        )
    sizes = gaps(plain, changes + 1 if flat else changes, centre=flat)
    groups = [
        (size, len(list(run))) for size, run in itertools.groupby(sizes[:changes])
    ]
    text = []
    for size, times in groups:
        body = f"k{size}, {step}" if size else step
        text.append(f"[{body}] × {times}" if times > 1 else body)
    if flat:
        text.append(f"k{sizes[-1]}")
    return {
        "instruction": ", ".join(text),
        "gaps": sizes,
        "final": stitches + (changes if kind == "increase" else -changes),
    }


def cmd_spread(args):
    result = spread(
        whole("stitches", number(args.stitches)),
        whole("number of changes", number(args.changes)),
        args.kind,
        args.flat,
    )
    return {
        "inputs": inputs(args),
        "result": result,
        "formula": "plain stitches shared as evenly as possible; k2tog uses 2 stitches, M1 uses none",
        "notes": ["Lace, cables, colourwork and fixed shaping lines may need different placement."],
    }


STARTING_POINT = "These proportions are a common starting point; check them against the pattern and measurements."


def sleeve(start, end, rows):
    positive("wrist stitches", end)
    positive("rows", rows)
    decrease_rows, leftover = divmod(start - end, 2)
    if end > start:
        raise ValueError(
            "this plans decreases from upper arm to wrist. For a cuff-up sleeve, swap the two counts and work increases at the same spacing"
        )
    if decrease_rows < 1:
        raise ValueError("the sleeve must lose at least 2 stitches")
    if decrease_rows > rows:
        raise ValueError(f"{decrease_rows} decrease rows don't fit in {rows} rows")
    sizes = gaps(rows, decrease_rows)
    plan = ", ".join(
        f"{n} gap{'s' * (n > 1)} of {size} rows"
        for size, run in itertools.groupby(sizes)
        for n in [len(list(run))]
    )
    return {"decrease_rows": decrease_rows, "gaps": sizes, "plan": plan, "leftover": leftover}


def raglan(total, per_line=1):
    positive("stitches per line", per_line)
    reserved = 4 * per_line
    remaining = total - reserved
    arm = nearest(Fraction(15 * max(remaining, 0), 100))
    front = (remaining - 2 * arm) // 2
    if front < 1:
        raise ValueError("too few stitches for a raglan yoke")
    return {"front": front, "back": remaining - 2 * arm - front, "sleeve": arm, "raglan": reserved}


def sock(stitches, toe_end=8):
    positive("toe stitches", toe_end)
    if stitches % 2:
        raise ValueError("use an even number of sock stitches")
    if stitches < toe_end + 4:
        raise ValueError("too few stitches for this sock")
    flap = stitches // 2
    side = (flap + 1) // 3
    toe_rounds, extra = divmod(stitches - toe_end, 4)
    return {
        "flap_stitches": flap,
        "flap_rows": flap,
        "turn_each_side": side,
        "turn_middle": flap - 2 * side,
        "pickup_each_side": (flap + 1) // 2,
        "toe_rounds": toe_rounds,
        "toe_stitches": toe_end + extra,
    }


def cmd_sleeve(args):
    result = sleeve(*(whole(n, number(getattr(args, n))) for n in ("start", "end", "rows")))
    notes = []
    if result["leftover"]:
        notes.append("1 stitch is left over: decrease it on its own, for example near the seam.")
    if any(size % 2 for size in result["gaps"]):
        notes.append("Knitting flat? Some of these land on wrong-side rows: move them to the nearest right-side row.")
    notes.append("Each decrease row removes one stitch at both edges. Check the sleeve length as you go.")
    return {
        "inputs": inputs(args),
        "result": result,
        "formula": "decrease rows = (start - end) / 2, spread over the rows",
        "notes": notes,
    }


def cmd_raglan(args):
    result = raglan(
        whole("stitches", number(args.stitches)),
        whole("stitches per line", number(args.per_line)),
    )
    notes = [
        "For the neckline stitches of a top-down raglan with four raglan lines.",
        STARTING_POINT,
    ]
    if result["back"] > result["front"]:
        notes.append("The extra stitch goes to the back.")
    return {
        "inputs": inputs(args),
        "result": result,
        "formula": "raglan stitches set aside, 15% of the rest to each sleeve, remainder split front and back",
        "notes": notes,
    }


def cmd_sock(args):
    result = sock(whole("stitches", number(args.stitches)), whole("toe stitches", number(args.toe_end)))
    notes = [STARTING_POINT, "For a classic heel flap only, not short-row or afterthought heels."]
    if result["toe_stitches"] != int(number(args.toe_end)):
        notes.append(f"The toe ends at {result['toe_stitches']} stitches, because each round removes 4.")
    return {
        "inputs": inputs(args),
        "result": result,
        "formula": "flap = half the stitches, as many rows; turn in thirds with equal sides; pick up half the flap rows; toe loses 4 per round",
        "notes": notes,
    }


def cmd_count(args):
    size = length(args.size, args.unit)
    positive("size", size)
    result = count(
        size,
        per_10cm(args.gauge, args.gauge_per),
        ease_percent(args.ease, size),
        whole("repeat", number(args.multiple)),
        whole("extra edge stitches", number(args.plus)),
    )
    return {
        "inputs": inputs(args),
        "result": result,
        "formula": "size in cm * (1 + ease / 100) * gauge per 10 cm / 10, rounded to the repeat",
        "notes": repeat_notes(result, result["target_cm"]) + ["Works for stitches or rows. Check edge stitches, ribbing and shaping against the pattern."],
    }


def cmd_resize(args):
    result = resize(
        whole("stitches", number(args.stitches)),
        per_10cm(args.pattern_gauge, args.gauge_per),
        per_10cm(args.your_gauge, args.gauge_per),
        whole("repeat", number(args.multiple)),
        whole("extra edge stitches", number(args.plus)),
    )
    return {
        "inputs": inputs(args),
        "result": result,
        "formula": "pattern stitches / pattern gauge * your gauge, rounded to the repeat",
        "notes": repeat_notes(result, result["pattern_cm"]) + ["This matches the width only. Recalculate lengths, row counts and shaping separately."],
    }


def inputs(args):
    return {k: v for k, v in vars(args).items() if k not in ("run", "command") and v is not None}


def cmd_gauge(args):
    result = gauge(
        number(args.stitches),
        length(args.width, args.unit),
        None if args.rows is None else number(args.rows),
        None if args.height is None else length(args.height, args.unit),
    )
    notes = []
    if result["rows_per_10cm"] is None:
        notes.append("Row gauge is missing: count rows too if the pattern gives lengths in rows.")
    return {
        "inputs": inputs(args),
        "result": result,
        "formula": "count / measured length in cm * 10 (1 in = 2.54 cm)",
        "notes": notes,
    }


def add_repeat(p):
    p.add_argument("--gauge-per", choices=("10cm", "4in"), default="10cm")
    p.add_argument("--multiple", default="1", help="stitch repeat")
    p.add_argument("--plus", default="0", help="extra stitches, as in 'multiple of 6 + 1'")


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
    return {"inputs": inputs(args), "result": {"answer": plain_sum(args.sum)}, "formula": args.sum, "notes": []}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("sum", help="a plain sum, such as '40 * 300'")
    p.add_argument("sum")
    p.set_defaults(run=cmd_sum)

    p = commands.add_parser("gauge", help="stitches and rows per 10 cm from a swatch")
    p.add_argument("--stitches", required=True)
    p.add_argument("--width", required=True)
    p.add_argument("--rows")
    p.add_argument("--height")
    p.add_argument("--unit", choices=("cm", "in"), default="cm")
    p.set_defaults(run=cmd_gauge)

    p = commands.add_parser("count", help="stitches or rows for a finished size")
    p.add_argument("--size", required=True)
    p.add_argument("--unit", choices=("cm", "in"), default="cm")
    p.add_argument("--gauge", required=True)
    p.add_argument("--ease", default="0", help="percent, or a length such as 5cm or 2in; negative for a snug fit")
    add_repeat(p)
    p.set_defaults(run=cmd_count)

    p = commands.add_parser("resize", help="pattern stitch count at your own gauge")
    p.add_argument("--stitches", required=True)
    p.add_argument("--pattern-gauge", required=True)
    p.add_argument("--your-gauge", required=True)
    add_repeat(p)
    p.set_defaults(run=cmd_resize)

    p = commands.add_parser("spread", help="space increases or decreases evenly")
    p.add_argument("--stitches", required=True)
    p.add_argument("--changes", required=True)
    p.add_argument("--kind", choices=("increase", "decrease"), required=True)
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--flat", action="store_true")
    how.add_argument("--round", action="store_true")
    p.set_defaults(run=cmd_spread)

    p = commands.add_parser("sleeve", help="paired sleeve decreases")
    for name in ("start", "end", "rows"):
        p.add_argument(f"--{name}", required=True)
    p.set_defaults(run=cmd_sleeve)

    p = commands.add_parser("raglan", help="divide neckline stitches")
    p.add_argument("--stitches", required=True)
    p.add_argument("--per-line", default="1")
    p.set_defaults(run=cmd_raglan)

    p = commands.add_parser("sock", help="classic heel flap and wedge toe")
    p.add_argument("--stitches", required=True)
    p.add_argument("--toe-end", default="8")
    p.set_defaults(run=cmd_sock)
    return parser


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
    try:
        output = args.run(args)
        output["signature"] = f"🧶 Calculated with Stitch Skills (knitting: {args.command})"
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(output, default=lambda value: round(float(value), 2), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
