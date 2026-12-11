"""The pattern documents and templates must agree with the validator.

Examples in pattern/*.md (marked with <!-- example:NAME -->) must validate as written. Templates must be
refused while they still contain `replace-me` and must validate once it is replaced.
"""

import os
import re
import sys
import tempfile
import unittest

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

from hivelib import miniyaml  # noqa: E402
from hivelib import selftest as fx  # noqa: E402

PATTERN = os.path.join(REPO, "pattern")
NOW = "2026-12-11T00:00:00Z"
REPORT = "# Report\n\nAll items routed.\n\n## Details\n\nSee the table.\n"


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as handle:
        return handle.read()


def example_blocks(path):
    """{name: code} for every fenced block that follows an <!-- example:NAME --> marker."""
    text = read(*path)
    found = {}
    for match in re.finditer(r"<!-- example:([a-z-]+) -->\s*```(?:yaml)?\n(.*?)```", text, re.S):
        found[match.group(1)] = match.group(2)
    return found


def fill(text):
    return re.sub("(?i)replace-me", "sample", text)


class ExampleTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="hive-pattern-test-")
        self.addCleanup(self._td.cleanup)
        self.ws = fx.make_workspace(os.path.join(self._td.name, "ws"))
        fx.write(os.path.join(self.ws, "evidence", "report.md"), REPORT)

    def check(self, *argv):
        return fx.run_cli(list(argv))

    def test_claim_schema_examples_validate(self):
        blocks = example_blocks(("pattern", "claim-schema.md"))
        self.assertEqual(sorted(blocks), ["completed", "truncated"])
        for name, code in blocks.items():
            path = os.path.join(self.ws, "contracts", "sort-intake", "instances",
                                "sort-intake-001.yaml" if name == "completed" else "sort-intake-002.yaml")
            fx.write(path, code)
            code_, out = self.check("contract", path)
            self.assertEqual(code_, 0, f"{name}: {out}")

    def test_receipt_example_validates(self):
        blocks = example_blocks(("pattern", "receipt-schema.md"))
        unit = os.path.join(self.ws, "artifacts", "intake", "done", "unit-b")
        fx.write(os.path.join(unit, "output.md"), "# Output\n")
        fx.write(os.path.join(unit, "receipt.yaml"), blocks["receipt"])
        code, out = self.check("receipt", os.path.join(unit, "receipt.yaml"))
        self.assertEqual(code, 0, out)

    def test_contract_template(self):
        template = read("pattern", "templates", "contract-instance.yaml")
        path = os.path.join(self.ws, "contracts", "replace-me", "instances", "replace-me-001.yaml")
        fx.write(path, template)
        code, out = self.check("contract", path)
        self.assertEqual(code, 1)
        self.assertIn("placeholder", out)
        filled = os.path.join(self.ws, "contracts", "sample", "instances", "sample-001.yaml")
        fx.write(filled, fill(template))
        code, out = self.check("contract", filled)
        self.assertEqual(code, 0, out)

    def test_receipt_template(self):
        template = read("pattern", "templates", "receipt.yaml")
        unit = os.path.join(self.ws, "artifacts", "intake", "done", "sample")
        fx.write(os.path.join(unit, "sample.md"), "# Output\n")
        fx.write(os.path.join(unit, "receipt.yaml"), template)
        self.assertEqual(self.check("receipt", os.path.join(unit, "receipt.yaml"))[0], 1)
        fx.write(os.path.join(unit, "receipt.yaml"), fill(template))
        code, out = self.check("receipt", os.path.join(unit, "receipt.yaml"))
        self.assertEqual(code, 0, out)

    def test_domain_rules_template(self):
        rules = read("pattern", "templates", "domain-rules.md")
        domain = os.path.join(self.ws, "artifacts", "sample")
        fx.write(os.path.join(domain, "RULES.md"), rules)
        for state in ("inbox", "accepted", "rejected"):
            fx.write(os.path.join(domain, state, "unit-" + state, "unit.md"), f"---\nstatus: {state}\n---\nx\n")
        unit = os.path.join(domain, "done", "unit-done")
        fx.write(os.path.join(unit, "receipt.yaml"), fill(read("pattern", "templates", "receipt.yaml")))
        fx.write(os.path.join(unit, "sample.md"), "# Output\n")
        code, out = self.check("topology", self.ws)
        self.assertEqual(code, 0, out)

    def test_knowledge_template(self):
        path = os.path.join(self.ws, "knowledge", "sample.md")
        fx.write(path, read("pattern", "templates", "knowledge-doc.md"))
        code, out = self.check("trust", path, "--now", NOW)
        self.assertEqual(code, 0, out)
        self.assertIn("tier=machine-confirmed", out)

    def test_review_brief_template(self):
        template = read("pattern", "templates", "review-brief.md")
        path = os.path.join(self._td.name, "brief.md")
        fx.write(path, template)
        self.assertEqual(self.check("brief", path)[0], 1)
        fx.write(path, fill(template))
        code, out = self.check("brief", path)
        self.assertEqual(code, 0, out)

    def test_decision_template_has_valid_frontmatter(self):
        meta, _, _ = miniyaml.split_frontmatter(read("pattern", "templates", "decision-entry.md"))
        self.assertEqual(meta["type"], "Decision")


class DocsTests(unittest.TestCase):
    def test_yaml_subset_doc_example_parses(self):
        match = re.search(r"## Supported\s+```yaml\n(.*?)```", read("docs", "yaml-subset.md"), re.S)
        self.assertIsNotNone(match)
        data = miniyaml.loads(match.group(1))
        self.assertEqual(data["same_indent_list"], ["a", "b"])
        self.assertEqual(data["flow_map"]["by"], "agent/1.0")
        self.assertEqual(data["quoted"], 'a "quoted" string')
        self.assertEqual(data["list"][1], {"key": "value", "other": "value"})

    def test_constitution_template_mentions_only_existing_pattern_files(self):
        text = read("pattern", "agents-template.md")
        for name in re.findall(r"\.hive/pattern/([a-z-]+\.md)", text):
            self.assertTrue(os.path.isfile(os.path.join(PATTERN, name)), name)
        for name in re.findall(r"\.hive/templates/([a-z-]+\.[a-z]+)", text):
            self.assertTrue(os.path.isfile(os.path.join(PATTERN, "templates", name)), name)


if __name__ == "__main__":
    unittest.main()
