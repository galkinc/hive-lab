"""Tests for the validator: the built-in suite must pass, plus direct checks of the OKF trust rules."""

import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from hivelib import selftest  # noqa: E402
from hivelib.trust import analyze  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 10, tzinfo=UTC)


class SelftestTests(unittest.TestCase):
    def test_builtin_suite_passes(self):
        self.assertEqual(selftest.run_selftest(verbose=False), 0)

    def test_every_invalid_contract_case_is_rejected_with_a_message(self):
        with tempfile.TemporaryDirectory(prefix="hive-checks-test-") as td:
            ws = selftest.make_workspace(os.path.join(td, "ws"))
            path = selftest.contract_path(ws)
            for label, expected, data in selftest.contract_cases():
                selftest.write(path, selftest.to_yaml(data))
                code, output = selftest.run_cli(["contract", path])
                self.assertEqual(code, expected, label)
                if expected == 1:
                    self.assertIn("FAIL: ", output, label)

class TrustTests(unittest.TestCase):
    def test_tiers(self):
        gen = {"by": "agent/1.0", "at": "2026-06-20T10:00:00Z"}
        self.assertEqual(analyze({"generated": gen}, NOW)["tier"], "unverified")
        machine = {"generated": gen, "verified": {"by": "process:nightly", "at": "2026-06-21T00:00:00Z"}}
        self.assertEqual(analyze(machine, NOW)["tier"], "machine-confirmed")
        human = {"generated": gen, "verified": [{"by": "process:nightly", "at": "2026-06-21T00:00:00Z"},
                                                {"by": "human:ann", "at": "2026-06-22T00:00:00Z"}]}
        self.assertEqual(analyze(human, NOW)["tier"], "human-reviewed")

    def test_rewrite_after_review_demotes_the_document(self):
        meta = {"generated": {"by": "agent/1.0", "at": "2026-07-01T00:00:00Z"},
                "verified": {"by": "human:ann", "at": "2026-06-22T00:00:00Z"}}
        result = analyze(meta, NOW)
        self.assertEqual(result["tier"], "unverified")
        self.assertTrue(any("predates generated.at" in n for n in result["notes"]))

    def test_stale_boundaries(self):
        at = dt.datetime(2026, 12, 10, tzinfo=UTC)
        self.assertTrue(analyze({"stale_after": at}, NOW)["stale"])  # now >= stale_after
        self.assertFalse(analyze({"stale_after": at}, at - dt.timedelta(seconds=1))["stale"])

    def test_date_only_is_start_of_utc_day(self):
        self.assertTrue(analyze({"stale_after": dt.date(2026, 12, 10)}, NOW)["stale"])
        self.assertFalse(analyze({"stale_after": dt.date(2026, 12, 11)}, NOW)["stale"])
        self.assertTrue(analyze({"stale_after": "2026-12-10"}, NOW)["stale"])

    def test_malformed_is_reported_and_never_fresh(self):
        result = analyze({"stale_after": "next tuesday"}, NOW)
        self.assertIsNone(result["stale"])
        self.assertTrue(result["problems"])

    def test_empty_and_null_equal_absent(self):
        for value in ("", "  ", None):
            result = analyze({"stale_after": value}, NOW)
            self.assertIsNone(result["stale"])
            self.assertEqual(result["problems"], [])

    def test_events_missing_by_or_at_are_ignored(self):
        meta = {"verified": [{"by": "human:ann"}, {"at": "2026-06-21T00:00:00Z"}]}
        result = analyze(meta, NOW)
        self.assertEqual(result["tier"], "unverified")
        self.assertEqual(len(result["notes"]), 2)


if __name__ == "__main__":
    unittest.main()
