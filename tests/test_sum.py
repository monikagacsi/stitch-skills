"""The plain-sum command is the same in all three calculators."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPTS = sorted((Path(__file__).parents[1] / "skills").glob("*/scripts/*.py"))


def run(script, text):
    return subprocess.run([sys.executable, str(script), "sum", text], capture_output=True, text=True)


class SumTest(unittest.TestCase):
    def test_sums(self):
        self.assertEqual(len(SCRIPTS), 3)
        cases = {"40 * 300": 12000, "5 * 50 - 200": 50, "(20 + 4) / 2": 12, "0.1 + 0.2": 0.3, "100 / 3": 33.33}
        for script in SCRIPTS:
            for text, answer in cases.items():
                with self.subTest(script=script.name, text=text):
                    self.assertEqual(json.loads(run(script, text).stdout)["result"]["answer"], answer)

    def test_anything_else_is_refused(self):
        for script in SCRIPTS:
            for text in ("1,000 * 3", "1.500 * 2", "4 / 0", "2 ** 9", "len('a')", "4 *", "", "x + 1", "True + 1", "1 + " * 200 + "1"):
                with self.subTest(script=script.name, text=text[:20]):
                    done = run(script, text)
                    self.assertEqual((done.returncode, done.stderr[:6]), (2, "error:"))


if __name__ == "__main__":
    unittest.main()
