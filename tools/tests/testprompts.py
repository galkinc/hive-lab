"""Prompts are checked mechanically: required sections, the exact protocol commands, existing tool paths.

This does NOT show that any real harness follows them; see pattern/harness-neutrality.md.
"""

import os
import re
import sys
import unittest

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

PROMPTS = os.path.join(REPO, "prompts")
NAMES = ("generic.md",)
SECTIONS = ("## Workspace", "## Read first, in this order", "## Protocol", "## If a command refuses", "## Limits",
            "## Final message")
COMMANDS = (
    "python3 tools/hive-run.py start --contract <CONTRACT_ID> --agent <AGENT_NAME> --file",
    "python3 tools/hive-check.py all .",
    "python3 tools/hive-run.py end --contract <CONTRACT_ID> --agent <AGENT_NAME> --file",
    "--human-ok",
)


def read_neutrality():
    with open(os.path.join(REPO, "pattern", "harness-neutrality.md"), encoding="utf-8") as handle:
        return handle.read()


class PromptTests(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(PROMPTS, name), encoding="utf-8") as handle:
            return handle.read()

    def test_all_prompts_exist(self):
        for name in NAMES:
            self.assertTrue(os.path.isfile(os.path.join(PROMPTS, name)), name)

    def test_required_sections_and_commands(self):
        for name in NAMES:
            text = self.read(name)
            for section in SECTIONS:
                self.assertIn(section, text, f"{name}: missing {section}")
            for command in COMMANDS:
                self.assertIn(command, text, f"{name}: missing command {command}")

    def test_referenced_tools_exist(self):
        for name in NAMES:
            for rel in set(re.findall(r"python3 (tools/[a-z-]+\.py)", self.read(name))):
                self.assertTrue(os.path.isfile(os.path.join(REPO, *rel.split("/"))), f"{name}: {rel}")

    def test_unrun_prompts_say_so(self):
        self.assertIn("not been run", read_neutrality())

    def test_the_shipped_commands_match_the_tool_options(self):
        from hivelib import runner

        parser = runner.build_parser()
        args = parser.parse_args(["start", "--contract", "x-1", "--agent", "a", "--file", "f.yaml", "--human-ok"])
        self.assertTrue(args.human_ok)
        args = parser.parse_args(["end", "--contract", "x-1", "--agent", "a", "--file", "f.yaml"])
        self.assertEqual(args.status, "success")
        args = parser.parse_args(["end", "--contract", "x-1", "--agent", "a", "--status", "error", "--error", "why"])
        self.assertEqual(args.error, "why")


if __name__ == "__main__":
    unittest.main()
