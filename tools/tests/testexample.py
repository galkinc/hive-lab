"""The seed-library example must be green, and breaking it in specific ways must turn it red."""

import os
import shutil
import sys
import tempfile
import unittest

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

from hivelib import selftest as fx  # noqa: E402

EXAMPLE = os.path.join(REPO, "examples", "seed-library")


class ExampleTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="hive-example-test-")
        self.addCleanup(self._td.cleanup)
        self.ws = os.path.join(self._td.name, "seed-library")
        shutil.copytree(EXAMPLE, self.ws)

    def run_all(self, *extra):
        return fx.run_cli(["all", self.ws, *extra])

    def path(self, *parts):
        return os.path.join(self.ws, *parts)

    def edit(self, rel, old, new):
        full = self.path(*rel.split("/"))
        with open(full, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn(old, text)
        with open(full, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace(old, new, 1))

    def test_pristine_example_is_green(self):
        code, out = self.run_all("--now", "2026-12-11T00:00:00Z")
        self.assertEqual(code, 0, out)
        self.assertIn("3 contract(s) checked", out)

    def test_every_document_has_the_expected_trust_tier(self):
        code, out = fx.run_cli(["trust", self.path("knowledge"), "--now", "2026-12-11T00:00:00Z"])
        self.assertEqual(code, 0, out)
        self.assertIn("seed-storage-guidelines.md: tier=human-reviewed", out)
        self.assertIn("germination-rates.md: tier=machine-confirmed", out)
        self.assertIn("label-rule.md: tier=unverified", out)

    def test_all_knowledge_goes_stale_in_the_far_future(self):
        code, out = self.run_all("--now", "2040-01-01T00:00:00Z")
        self.assertEqual(code, 1)
        self.assertEqual(out.count("stale (stale_after"), 3, out)

    def test_status_field_disagreeing_with_folder(self):
        self.edit("artifacts/seed-donations/accepted/lot-0101/unit.md", "status: accepted", "status: inbox")
        code, out = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("disagrees with the folder", out)

    def test_unit_in_two_states(self):
        shutil.copytree(self.path("artifacts", "seed-donations", "inbox", "lot-0106"),
                        self.path("artifacts", "seed-donations", "accepted", "lot-0106"))
        self.edit("artifacts/seed-donations/accepted/lot-0106/unit.md", "status: inbox", "status: accepted")
        code, out = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("exactly one state folder", out)

    def test_missing_receipt(self):
        os.remove(self.path("artifacts", "seed-donations", "accepted", "lot-0102", "receipt.yaml"))
        code, out = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("requires a receipt.yaml", out)

    def test_unverified_row_blocks_the_merge(self):
        self.edit("contracts/intake-triage/instances/2026-12-01-intake-triage-001.yaml",
                  "      verified: true", "      verified: false")
        code, out = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("merge gate", out)

    def test_citation_that_does_not_resolve(self):
        self.edit("contracts/intake-triage/instances/2026-12-01-intake-triage-001.yaml",
                  "report.md:7", "report.md:700")
        code, out = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("lines out of range", out)

    def test_flagged_contract_without_its_brief(self):
        os.remove(self.path("reviews", "2026-12-04-label-rule-change-001.md"))
        code, out = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("does not exist", out)

    def test_double_claim_in_a_run_log(self):
        log = self.path("logs", "2026-12-01-intake-triage-001.jsonl")
        with open(log, encoding="utf-8") as handle:
            first = handle.readline()
        with open(log, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(first + first.replace("agent-a", "agent-b"))
        code, out = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("double claim", out)

    def test_proposal_rewritten_after_the_fact_is_caught_by_transition(self):
        original = self.path("contracts", "intake-triage", "instances", "2026-12-01-intake-triage-001.yaml")
        edited = os.path.join(self._td.name, "edited.yaml")
        shutil.copy(original, edited)
        with open(edited, encoding="utf-8") as handle:
            text = handle.read()
        with open(edited, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace("0 lots in a different state than the hand sort", "at most 2 lots differ"))
        code, out = fx.run_cli(["transition", original, edited])
        self.assertEqual(code, 1)
        self.assertIn("proposal is frozen", out)


if __name__ == "__main__":
    unittest.main()
