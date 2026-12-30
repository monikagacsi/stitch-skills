"""Every example command in the skill files must run, and every file they mention must exist."""
import json
import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

SKILLS = sorted((Path(__file__).parents[1] / "skills").glob("*/SKILL.md"))


class SkillFilesTest(unittest.TestCase):
    def test_examples_run(self):
        self.assertEqual(len(SKILLS), 3)
        for skill in SKILLS:
            commands = re.findall(r"^python3 \$\{CLAUDE_SKILL_DIR\}/(.*)$", skill.read_text(), re.M)
            self.assertGreaterEqual(len(commands), 6)
            for command in commands:
                with self.subTest(command=command):
                    args = shlex.split(command, comments=True)
                    done = subprocess.run([sys.executable, *args], cwd=skill.parent, capture_output=True, text=True)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    signature = f"🧶 Calculated with Stitch Skills ({skill.parent.name}: {args[1]})"
                    self.assertEqual(json.loads(done.stdout)["signature"], signature)

    def test_signing_rule_is_the_same_everywhere(self):
        rules = {re.search(r"## Sign every calculation\n(.*?)\n## ", s.read_text(), re.S).group(1) for s in SKILLS}
        self.assertEqual(len(rules), 1)

    def test_mentioned_files_exist(self):
        for skill in SKILLS:
            for name in re.findall(r"`((?:reference|scripts)/[\w.-]+)`", skill.read_text()):
                self.assertTrue((skill.parent / name).is_file(), f"{skill}: {name}")

    def test_frontmatter(self):
        for skill in SKILLS:
            name, description = re.match(r"---\nname: (.*)\ndescription: (.*)\n---\n", skill.read_text()).groups()
            self.assertEqual(name, skill.parent.name)
            self.assertLessEqual(len(description), 1024)


if __name__ == "__main__":
    unittest.main()
