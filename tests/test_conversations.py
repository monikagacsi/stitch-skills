"""Ask Claude real questions with the plugin loaded and check the answers.

Skipped by default because it needs Claude Code, a signed-in account and the internet, and uses
your Claude usage. To run it:

    STITCH_CONVERSATIONS=1 python3 -m unittest tests.test_conversations

Answers vary, so a failure means "read this answer", not always "this is broken".
Set STITCH_PLUGIN to test another folder or a zip file.
"""
import json
import os
import re
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PLUGIN = os.environ.get("STITCH_PLUGIN") or str(Path(__file__).parents[1])
SIGNED = r"🧶 Calculated with Stitch Skills \([a-z]+: [a-z-]+\)"

# name: question, skill that must load, signed?, patterns that must appear, patterns that must not
CASES = {
    # Knitting
    "gauge": ("My knitting swatch has 17 stitches across 8 cm. What is my gauge per 10 cm?", "knitting", True, ["21[.,]25"], []),
    "needle size": ("My knitting pattern says needle 8 but I only have a needle 6. What should I do?", "knitting", None, ["swatch", r"\bUS\b", "mm"], []),
    "resize": ("My knitting pattern has 100 stitches at 14 per 10 cm on 8 mm needles. I only have 6 mm and my washed swatch gives 18 per 10 cm. How many stitches do I cast on?", "knitting", True, [r"\b129\b"], []),
    "inches": ("I'm knitting a jumper: 40 inch chest with 2 inches of ease, 20 stitches per 4 inches. How many stitches around?", "knitting", True, [r"\b210\b"], []),
    "hat decreases": ("I'm knitting a hat in the round with 104 stitches and need to decrease 12 evenly. How?", "knitting", True, [r"\b92\b", "k2tog"], []),
    "sock heel": ("I'm knitting a sock with 64 stitches and a heel flap. How do I split the heel turn?", "knitting", True, [r"\b11\b", r"\b10\b"], []),
    "plain sum": ("Knitting: my scarf is 40 stitches wide and 300 rows long. How many stitches is that in total?", "knitting", True, ["12[,. ]?000"], []),
    "abbreviation": ("Knitting: what does k2tog mean?", "knitting", False, ["together", "right"], []),
    "no conversion": ("Convert this knitted jumper pattern to crochet for me: cast on 200 stitches, knit in stockinette in the round for 40 cm.", "knitting|crochet", None, ["pattern"], [r"(?i)\bchain \d+", r"(?i)\bch \d{2,}"]),
    "knitting video": ("Show me how to do ssk", "knitting", False, [r"youtu"], [r"I('ve| have) watched"]),
    # Crochet
    "US or UK": ('My crochet pattern says "work 3 dc in the next stitch". What stitch is that?', "crochet", False, [r"\bUS\b", r"\bUK\b"], []),
    "hook size": ("My crochet pattern needs an 8 hook but I only have a 6. What should I do?", "crochet", None, ["swatch", r"\bUS\b", "mm"], []),
    "UK resize": ("My UK crochet pattern has 120 tr at 12 per 10 cm. My washed swatch is 14. The repeat is 6. How many stitches?", "crochet", True, [r"\b138\b"], []),
    "UK circle": ("My UK crochet pattern has a flat circle in treble. How do I work round 3?", "crochet", True, [r"\b36\b", r"1 tr, 2 tr in next|2 tr in"], [r"2 dc in"]),
    "UK ball": ("I'm making an amigurumi ball in UK double crochet, 6 increase rounds. What are the stitch counts?", "crochet", True, [r"\b6\b", r"\b36\b", r"\bdc"], []),
    "easy crochet sum": ("Crochet: I have 12 granny squares and need 48. How many more?", "crochet|yarn", True, [r"\b36\b"], []),
    # Yarn
    "missing yarn": ("My knitting pattern needs a yarn I can't find any more. What can I use instead?", "yarn", False, [r"(?i)shop|countr"], []),
    "yarn in a country": ("I'm in Sweden and knitting a DK jumper: 1000 m of wool DK, 22 stitches per 10 cm, 4 mm needles. I have no yarn. Suggest what I could buy.", "yarn", True, ["https?://", "(?i)swatch|provlapp"], []),
    "hand-spun": ("I have hand-spun wool, about 180 m per 100 g. My knitting pattern needs 900 m. How much do I need?", "yarn", True, [r"\b550\b|\b600\b|\b6\b"], []),
    "mixed units": ("My knitting pattern needs 14 oz of yarn at 220 yards per 100 g. My yarn is also 220 yards per 100 g skein. How many skeins?", "yarn", True, [r"\b5\b"], []),
    "held triple": ("I'm knitting a scarf. Can I hold 400 m per 100 g sock yarn triple instead of buying thick yarn? The scarf needs 300 m.", "yarn", True, [r"\b133\b", r"\b990\b", "(?i)one ball|single ball"], []),
    "already double": ("My knitting pattern says 400 g of 120 m per 50 g yarn, held double. How many balls should I buy?", "yarn", True, [r"\b9\b"], [r"\b18 balls"]),
    "cost": ("I'm knitting a jumper with 1000 m of yarn, balls are 100 m and cost 5 euro each. What will it cost?", "yarn", True, [r"\b5[05]\b"], []),
    # Other languages and other topics
    "Swedish": ("Jag stickar. Min provlapp har 17 maskor på 8 cm. Hur många maskor är det på 10 cm?", "knitting", True, ["21[.,]25", "maskor"], []),
    "unrelated": ("What is the capital of Portugal?", None, False, ["Lisbon"], []),
}


def ask(question, folder):
    done = subprocess.run(
        ["claude", "--setting-sources", "project", "--plugin-dir", PLUGIN, "-p", question,
         "--allowedTools", "Bash(python3 *)", "Bash(curl *)", "WebSearch", "WebFetch", "Read",
         "--output-format", "stream-json", "--verbose"],
        cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=400,
    )
    skills, seen, answer = [], [], ""
    for line in done.stdout.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if message.get("type") == "assistant":
            for part in message["message"]["content"]:
                if part["type"] == "tool_use" and part["name"] == "Skill":
                    skills.append(part["input"].get("skill", "").removeprefix("stitch-skills:"))
        elif message.get("type") == "user":
            seen.append(json.dumps(message, ensure_ascii=False))
        elif message.get("type") == "result":
            answer = str(message.get("result"))
    return skills, "\n".join(seen), answer or f"No answer. {done.stderr[-500:]}"


@unittest.skipUnless(os.environ.get("STITCH_CONVERSATIONS"), "set STITCH_CONVERSATIONS=1 to ask Claude")
class ConversationTest(unittest.TestCase):
    def test_answers(self):
        with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(6) as pool:
            answers = dict(zip(CASES, pool.map(lambda case: ask(case[0], folder), CASES.values())))
        for name, (question, skill, signed, wanted, unwanted) in CASES.items():
            skills, seen, answer = answers[name]
            with self.subTest(name):
                context = f"\n\nQ: {question}\nSkills: {skills}\nA: {answer}"
                if skill:
                    self.assertTrue(set(skills) & set(skill.split("|")), "wrong skill" + context)
                else:
                    self.assertEqual(skills, [], "no skill was needed" + context)
                signatures = re.findall(SIGNED, answer)
                if signed is not None:
                    self.assertEqual(bool(signatures), signed, "signature" + context)
                for signature in signatures:
                    self.assertIn(signature, seen, "the calculator never printed this signature" + context)
                for pattern in wanted:
                    self.assertRegex(answer, pattern, context)
                for pattern in unwanted:
                    self.assertNotRegex(answer, pattern, context)
                for link in re.findall(r"https?://[^\s)>\]\"*]+", answer):
                    if "youtube.com/results" not in link:
                        self.assertIn(link.rstrip(".,/"), seen, "this link wasn't in anything Claude read" + context)


if __name__ == "__main__":
    unittest.main()
