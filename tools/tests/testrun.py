"""Tests for hive-run: single-writer lock, claim bookkeeping and the human go-ahead gate."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, TOOLS)

from hivelib import selftest as fx  # noqa: E402

RUN = os.path.join(TOOLS, "hive-run.py")
CHECK = os.path.join(TOOLS, "hive-check.py")


def slurp(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def run(*args, **kwargs):
    return subprocess.run([sys.executable, RUN, *args], capture_output=True, text=True, **kwargs)


def check(*args):
    return subprocess.run([sys.executable, CHECK, *args], capture_output=True, text=True)


class RunTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="hive-run-test-")
        self.addCleanup(self._td.cleanup)
        self.ws = fx.make_workspace(os.path.join(self._td.name, "ws"))

    def put(self, name="demo-001", **changes):
        data = fx.base_contract("ready")
        data["id"] = name
        for key, value in changes.items():
            data[key] = value
        path = fx.contract_path(self.ws, name)
        fx.write(path, fx.to_yaml(data))
        return path

    def read_log(self, name):
        with open(os.path.join(self.ws, "logs", f"{name}.jsonl"), encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def marker(self, name):
        return os.path.join(self.ws, "tmp", "contracts", name, ".inprocess")

    def test_full_cycle(self):
        path = self.put()
        started = run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        self.assertEqual(started.returncode, 0, started.stdout + started.stderr)
        self.assertTrue(os.path.isfile(self.marker("demo-001")))
        text = slurp(path)
        self.assertIn('status: claimed', text)
        self.assertIn('claimed_by: agent-a', text)
        self.assertEqual(self.read_log("demo-001")[0]["event"], "start")
        self.assertEqual(check("contract", path).returncode, 0)
        self.assertEqual(check("claims", self.ws).returncode, 0)

        # ending without a close-out is refused and the lock stays
        refused = run("end", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertTrue(os.path.isfile(self.marker("demo-001")))

        # add the close-out, then end for real
        data = fx.base_contract("claimed")
        data["closeout"] = fx.base_closeout()
        fx.write(path, fx.to_yaml(data))
        ended = run("end", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        self.assertEqual(ended.returncode, 0, ended.stdout)
        self.assertFalse(os.path.exists(self.marker("demo-001")))
        self.assertIn('status: completed', slurp(path))
        self.assertEqual([e["event"] for e in self.read_log("demo-001")], ["start", "end"])
        self.assertEqual(check("contract", path).returncode, 0)
        self.assertEqual(check("claims", self.ws).returncode, 0)

    def test_second_start_is_refused(self):
        path = self.put()
        self.assertEqual(run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws).returncode, 0)
        second = run("start", "-c", "demo-001", "-a", "agent-b", "--root", self.ws)
        self.assertEqual(second.returncode, 1)
        self.assertIn("already in process", second.stdout)
        self.assertIn("agent-a", second.stdout)
        self.assertEqual(len(self.read_log("demo-001")), 1, "the refused start must not be logged")

    def test_only_a_ready_contract_can_be_claimed(self):
        path = self.put(status="draft")
        refused = run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        self.assertEqual(refused.returncode, 1)
        self.assertFalse(os.path.exists(self.marker("demo-001")))

    def test_human_gate(self):
        path = self.put(human_review_required=True)
        refused = run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("--human-ok", refused.stdout)
        self.assertFalse(os.path.exists(self.marker("demo-001")))
        allowed = run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws, "--human-ok")
        self.assertEqual(allowed.returncode, 0, allowed.stdout)

    def test_only_the_holder_can_end(self):
        path = self.put()
        run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        refused = run("end", "-c", "demo-001", "-a", "agent-b", "--root", self.ws)
        self.assertEqual(refused.returncode, 1)
        self.assertTrue(os.path.isfile(self.marker("demo-001")))

    def test_end_without_start(self):
        self.put()
        self.assertEqual(run("end", "-c", "demo-001", "-a", "agent-a", "--root", self.ws).returncode, 1)

    def test_failed_end_records_the_error(self):
        path = self.put()
        run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        ended = run("end", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws,
                    "--status", "error", "--error", "input folder was empty")
        self.assertEqual(ended.returncode, 0, ended.stdout)
        text = slurp(path)
        self.assertIn('status: failed', text)
        self.assertIn('error: "input folder was empty"', text)
        self.assertEqual(check("contract", path).returncode, 0, check("contract", path).stdout)

    def test_error_status_needs_a_reason(self):
        path = self.put()
        run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        self.assertEqual(run("end", "-c", "demo-001", "-a", "agent-a", "--root", self.ws, "--status", "error").returncode, 2)

    def test_bad_contract_id_is_a_usage_error(self):
        self.assertEqual(run("start", "-c", "Not Kebab", "-a", "agent-a", "--root", self.ws).returncode, 2)

    def test_end_requires_an_agent(self):
        self.put()
        self.assertEqual(run("end", "-c", "demo-001", "--root", self.ws).returncode, 2)

    def test_end_refuses_another_contracts_file(self):
        path_a = self.put("demo-001")
        path_b = self.put("demo-002")
        run("start", "-c", "demo-001", "-a", "agent-a", "-f", path_a, "--root", self.ws)
        run("start", "-c", "demo-002", "-a", "agent-b", "-f", path_b, "--root", self.ws)
        # agent-a holds demo-001 but points at demo-002's file
        data = fx.base_contract("claimed")
        data["closeout"] = fx.base_closeout()
        data["id"] = "demo-002"
        data["claimed_by"] = "agent-a"
        fx.write(path_b, fx.to_yaml(data))
        refused = run("end", "-c", "demo-001", "-a", "agent-a", "-f", path_b, "--root", self.ws)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertIn("does not describe contract", refused.stdout)
        self.assertTrue(os.path.isfile(self.marker("demo-001")))
        self.assertTrue(os.path.isfile(self.marker("demo-002")))

    def test_a_late_claimant_cannot_overwrite_a_finished_contract(self):
        path = self.put()
        run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        data = fx.base_contract("claimed")
        data["closeout"] = fx.base_closeout()
        fx.write(path, fx.to_yaml(data))
        self.assertEqual(run("end", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws).returncode, 0)
        before = slurp(path)
        late = run("start", "-c", "demo-001", "-a", "agent-b", "-f", path, "--root", self.ws)
        self.assertEqual(late.returncode, 1, late.stdout)
        self.assertEqual(slurp(path), before, "the completed contract must not be touched")
        self.assertFalse(os.path.exists(self.marker("demo-001")), "a refused claim must not leave a lock")
        self.assertEqual(check("claims", self.ws).returncode, 0)

    def test_a_refused_start_leaves_no_lock(self):
        path = self.put(status="draft")
        self.assertEqual(run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws).returncode, 1)
        self.assertFalse(os.path.exists(self.marker("demo-001")))
        self.assertFalse(os.path.exists(os.path.join(self.ws, "logs", "demo-001.jsonl")))

    def test_end_checks_the_file_says_claimed_by_the_caller(self):
        path = self.put()
        run("start", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        data = fx.base_contract("claimed")
        data["claimed_by"] = "agent-z"
        data["closeout"] = fx.base_closeout()
        fx.write(path, fx.to_yaml(data))
        refused = run("end", "-c", "demo-001", "-a", "agent-a", "-f", path, "--root", self.ws)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("claimed by", refused.stdout)

    def test_lock_only_start_and_end_warn_and_log_that_nothing_was_validated(self):
        self.put()
        started = run("start", "-c", "demo-001", "-a", "agent-a", "--root", self.ws)
        self.assertEqual(started.returncode, 0)
        self.assertIn("WARNING", started.stdout)
        ended = run("end", "-c", "demo-001", "-a", "agent-a", "--root", self.ws)
        self.assertEqual(ended.returncode, 0)
        self.assertIn("WARNING", ended.stdout)
        events = self.read_log("demo-001")
        self.assertEqual([e["event"] for e in events], ["start", "end"])
        self.assertFalse(events[0]["validated"])
        self.assertFalse(events[1]["validated"])
        # the lock is free again, and a second start-end cycle keeps the log well ordered
        self.assertEqual(run("start", "-c", "demo-001", "-a", "agent-b", "--root", self.ws).returncode, 0)
        self.assertEqual([e["event"] for e in self.read_log("demo-001")], ["start", "end", "start"])

    def test_concurrent_starts_have_exactly_one_winner(self):
        for round_number in range(5):
            name = f"race-{round_number}"
            self.put(name)
            procs = [
                subprocess.Popen(
                    [sys.executable, RUN, "start", "-c", name, "-a", f"agent-{n}", "-f", fx.contract_path(self.ws, name),
                     "--root", self.ws],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                for n in range(8)
            ]
            codes = []
            for proc in procs:
                proc.communicate()
                codes.append(proc.returncode)
            self.assertEqual(codes.count(0), 1, f"round {round_number}: exit codes {codes}")
            self.assertEqual(codes.count(1), 7, f"round {round_number}: exit codes {codes}")
            events = self.read_log(name)
            self.assertEqual([e["event"] for e in events], ["start"])
            self.assertEqual(check("claims", self.ws).returncode, 0)


if __name__ == "__main__":
    unittest.main()
