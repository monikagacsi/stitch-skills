#!/usr/bin/env python3
"""Exact yarn calculations: amounts, substitution, price, strands, stripes. Prints JSON."""
import argparse
import ast
import json
import math
import operator
import random
import re
import sys
from fractions import Fraction

METRES = {"m": Fraction(1), "yd": Fraction(9144, 10000)}
GRAMS = {"g": Fraction(1), "oz": Fraction(283495, 10000)}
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


def positive(name, value):
    if value <= 0:
        raise ValueError(f"{name} must be more than zero")


def whole(name, value):
    if Fraction(value).denominator != 1:
        raise ValueError(f"{name} must be a whole number")
    return int(value)


def buy(metres, skein_m, skein_g, allowance_pct):
    """Skeins needed for a length, after adding the allowance."""
    positive("length needed", metres)
    positive("skein length", skein_m)
    positive("skein weight", skein_g)
    if allowance_pct < 0:
        raise ValueError("the allowance can't be negative")
    total = metres * (1 + Fraction(allowance_pct) / 100)
    skeins = math.ceil(total / skein_m)
    return {"metres": total, "skeins": skeins, "grams_to_buy": skeins * skein_g}


def to_metres(grams, skein_m, skein_g):
    positive("yarn weight", grams)
    positive("skein length", skein_m)
    positive("skein weight", skein_g)
    return Fraction(grams) / skein_g * skein_m


def amount(grams, skein_m, skein_g, allowance_pct=10):
    return buy(to_metres(grams, skein_m, skein_g), skein_m, skein_g, allowance_pct)


def substitute(grams, old_m, old_g, new_m, new_g, allowance_pct=10):
    return buy(to_metres(grams, old_m, old_g), new_m, new_g, allowance_pct)


def from_swatch(craft, swatch_g, swatch_cm2, project_cm2, skein_m, skein_g, allowance_pct=10):
    if craft not in ("knitting", "crochet"):
        raise ValueError("say whether the swatch is knitting or crochet")
    positive("swatch weight", swatch_g)
    positive("swatch area", swatch_cm2)
    positive("project area", project_cm2)
    grams = Fraction(swatch_g) / swatch_cm2 * project_cm2
    result = amount(grams, skein_m, skein_g, allowance_pct)
    return {"craft": craft, "grams": grams * (1 + Fraction(allowance_pct) / 100), **result}


def compare(skein_m, skein_g, price=None):
    positive("skein length", skein_m)
    positive("skein weight", skein_g)
    if price is not None:
        positive("price", price)
    return {
        "m_per_100g": Fraction(skein_m) / skein_g * 100,
        "price_per_100m": None if price is None else Fraction(price) / skein_m * 100,
        "price_per_100g": None if price is None else Fraction(price) / skein_g * 100,
    }


def strands(m_per_100g):
    if len(m_per_100g) < 2:
        raise ValueError("give at least two strands")
    for value in m_per_100g:
        positive("metres per 100 g", value)
    return {"combined_m_per_100g": 1 / sum(1 / Fraction(value) for value in m_per_100g)}


def stripes(rows, colours, narrowest, widest, seed):
    for name, value in (("rows", rows), ("narrowest stripe", narrowest)):
        positive(name, value)
    if not 2 <= colours <= 26:
        raise ValueError("use 2 to 26 colours")
    if widest < narrowest:
        raise ValueError("the widest stripe can't be narrower than the narrowest")
    pick = random.Random(seed)
    result, left, last = [], rows, None
    while left:
        colour = pick.choice([c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[:colours] if c != last])
        size = min(pick.randint(narrowest, widest), left)
        result.append([colour, size])
        left -= size
        last = colour
    return {"stripes": result}


def metres(text, args):
    return measure(text, METRES, args.length_unit)


def grams(text, args):
    return measure(text, GRAMS, args.weight_unit)


def strand_count(args):
    count = whole("strands", number(args.strands))
    positive("strands", count)
    return count


def allowance_note(args):
    return f"Includes a {args.allowance}% allowance. Yarn use varies with tension and stitch pattern."


def strand_notes(args):
    if strand_count(args) == 1:
        return []
    return ["Assumes the pattern's amount is for a single strand. If its total already covers all strands, use --strands 1."]


def add_cost(result, args):
    if args.price is not None:
        price = number(args.price)
        positive("price", price)
        result["cost"] = result["skeins"] * price
    return result


def cmd_amount(args):
    skein_m, skein_g = metres(args.skein_length, args), grams(args.skein_weight, args)
    if args.length is not None:
        needed = metres(args.length, args)
    else:
        needed = to_metres(grams(args.weight, args), skein_m, skein_g)
    result = buy(needed * strand_count(args), skein_m, skein_g, number(args.allowance))
    return add_cost(result, args), "length needed * strands * (1 + allowance), / length per skein, rounded up", [allowance_note(args)] + strand_notes(args)


def cmd_substitute(args):
    needed = to_metres(grams(args.weight, args), metres(args.old_length, args), grams(args.old_weight, args))
    result = buy(
        needed * strand_count(args),
        metres(args.new_length, args),
        grams(args.new_weight, args),
        number(args.allowance),
    )
    return (
        add_cost(result, args),
        "original yarn's total length * strands * (1 + allowance), / new length per skein, rounded up",
        strand_notes(args)
        + [
            allowance_note(args),
            "Assumes the new yarn matches the pattern's gauge. If it doesn't, weigh a swatch and use from-swatch.",
        ],
    )


def cmd_from_swatch(args):
    scale = CM[args.unit]
    width, height = measure(args.swatch_width, CM, args.unit), measure(args.swatch_height, CM, args.unit)
    positive("swatch width", width)
    positive("swatch height", height)
    result = from_swatch(
        args.craft,
        grams(args.swatch_weight, args),
        width * height,
        number(args.project_area) * scale * scale,
        metres(args.skein_length, args),
        grams(args.skein_weight, args),
        number(args.allowance),
    )
    return (
        result,
        "swatch weight / swatch area * project area * (1 + allowance)",
        [
            allowance_note(args),
            "Only as good as the swatch: same yarn, craft, tool and stitch. Weigh it without the cast-on tail, on a scale that shows part grams.",
        ],
    )


def cmd_compare(args):
    result = compare(
        metres(args.skein_length, args),
        grams(args.skein_weight, args),
        None if args.price is None else number(args.price),
    )
    return result, "length / weight * 100; price / length * 100; price / weight * 100", [
        "Similar length per 100 g doesn't guarantee the same thickness or gauge."
    ]


def cmd_strands(args):
    return (
        strands([number(value) for value in args.m_per_100g]),
        "1 / (1/a + 1/b + ...)",
        ["Compare this with a single yarn's length per 100 g, then swatch: held-together strands behave differently."],
    )


def cmd_stripes(args):
    values = [
        whole(name, number(getattr(args, name)))
        for name in ("rows", "colours", "narrowest", "widest", "seed")
    ]
    result = stripes(*values)
    used = {colour for colour, _ in result["stripes"]}
    unused = [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[: values[1]] if c not in used]
    notes = [f"Not used in this plan: {', '.join(unused)}. Try another seed."] if unused else []
    return (
        result,
        "random stripes within the limits; the same seed gives the same plan",
        ["The last stripe is shortened if needed. Weigh leftovers first; this plans rows, not yarn."] + notes,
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

    def add(name, run, text, *required, units=True, extra=True):
        p = commands.add_parser(name, help=text)
        for option in required:
            p.add_argument(f"--{option}", required=True)
        if units:
            p.add_argument("--length-unit", choices=METRES, default="m")
            p.add_argument("--weight-unit", choices=GRAMS, default="g")
        if extra:
            p.add_argument("--allowance", default="10", help="percent")
        p.set_defaults(run=run)
        return p

    p = commands.add_parser("sum", help="a plain sum, such as '40 * 300'")
    p.add_argument("sum")
    p.set_defaults(run=cmd_sum)
    p = add("amount", cmd_amount, "skeins for a pattern", "skein-length", "skein-weight")
    need = p.add_mutually_exclusive_group(required=True)
    need.add_argument("--weight", help="yarn the pattern needs, by weight")
    need.add_argument("--length", help="yarn the pattern needs, by length")
    p.add_argument("--strands", default="1", help="strands of this yarn held together")
    p.add_argument("--price", help="price per skein, for the total cost")
    p = add("substitute", cmd_substitute, "skeins of a different yarn", "weight", "old-length", "old-weight", "new-length", "new-weight")
    p.add_argument("--strands", default="1", help="strands of the new yarn held together")
    p.add_argument("--price", help="price per new skein, for the total cost")
    p = add("from-swatch", cmd_from_swatch, "yarn estimate from a weighed swatch",
            "swatch-weight", "swatch-width", "swatch-height", "project-area", "skein-length", "skein-weight")
    p.add_argument("--craft", choices=("knitting", "crochet"), required=True)
    p.add_argument("--unit", choices=CM, default="cm", help="for the swatch and project area")
    p = add("compare", cmd_compare, "length and price per 100 g and 100 m", "skein-length", "skein-weight", extra=False)
    p.add_argument("--price")
    p = add("strands", cmd_strands, "combined thickness of strands held together", units=False, extra=False)
    p.add_argument("--m-per-100g", nargs="+", required=True)
    p = add("stripes", cmd_stripes, "random stripe plan", "rows", "colours", "narrowest", "widest", units=False, extra=False)
    p.add_argument("--seed", default="1")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        result, formula, notes = args.run(args)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    shown = {k: v for k, v in vars(args).items() if k not in ("run", "command") and v is not None}
    output = {"inputs": shown, "result": result, "formula": formula, "notes": notes}
    output["signature"] = f"🧶 Calculated with Stitch Skills (yarn: {args.command})"
    print(json.dumps(output, default=lambda value: round(float(value), 2), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
