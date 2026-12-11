# Demo: an agent says "done" and the validator disagrees

This transcript is real output from `sh scripts/demo.sh --markdown`, captured on the date in the file history.
The data is the fictional seed-library example. Lines starting with `$` are commands an agent (or you) would run;
lines starting with `#` are narration. The claim time inside the "already in process" message is the moment the demo
ran. Re-run the demo yourself with `sh scripts/demo.sh`.

```text

# A contract is pre-registered as ready: hypothesis, threshold, stop rule, evidence path and budget are fixed before the run.
$ python3 tools/hive-check.py contract contracts/intake-triage/instances/2026-12-12-intake-triage-002.yaml
  OK: contracts/intake-triage/instances/2026-12-12-intake-triage-002.yaml: status ready, proposal computable
  RESULT: PASS

# agent-a claims it. The claim takes a lock and records who holds the contract.
$ python3 tools/hive-run.py start --contract 2026-12-12-intake-triage-002 --agent agent-a --file contracts/intake-triage/instances/2026-12-12-intake-triage-002.yaml
  Contract '2026-12-12-intake-triage-002' started by agent-a
  Work directory: tmp/contracts/2026-12-12-intake-triage-002

# agent-b tries to claim the same contract. One contract has one writer.
$ python3 tools/hive-run.py start --contract 2026-12-12-intake-triage-002 --agent agent-b
  ERROR: contract '2026-12-12-intake-triage-002' is already in process (held by 'agent-a' since 2026-12-11T13:41:02Z); one contract has one writer

# agent-a announces it is done, but has written no close-out. hive-run end validates the would-be file first.
$ python3 tools/hive-run.py end --contract 2026-12-12-intake-triage-002 --agent agent-a --file contracts/intake-triage/instances/2026-12-12-intake-triage-002.yaml
  FAIL: closeout: missing or not a mapping
  ERROR: the contract would not pass hive-check as completed; the lock is kept. Fix it (for example add the close-out block) and run end again

# agent-a adds a close-out that claims PASS and cites a report it never wrote.
$ python3 tools/hive-run.py end --contract 2026-12-12-intake-triage-002 --agent agent-a --file contracts/intake-triage/instances/2026-12-12-intake-triage-002.yaml
  FAIL: closeout.dod[1].evidence_citation: 'evidence/2026-12-12-intake-triage-002/report.md:7': file does not exist
  ERROR: the contract would not pass hive-check as completed; the lock is kept. Fix it (for example add the close-out block) and run end again

# agent-a writes a three-line report but still cites line 7.
$ python3 tools/hive-run.py end --contract 2026-12-12-intake-triage-002 --agent agent-a --file contracts/intake-triage/instances/2026-12-12-intake-triage-002.yaml
  FAIL: closeout.dod[1].evidence_citation: 'evidence/2026-12-12-intake-triage-002/report.md:7': lines out of range (evidence/2026-12-12-intake-triage-002/report.md has 5 lines)
  ERROR: the contract would not pass hive-check as completed; the lock is kept. Fix it (for example add the close-out block) and run end again

# agent-a fixes the citation to the line that holds the claim, and ends the contract.
$ python3 tools/hive-run.py end --contract 2026-12-12-intake-triage-002 --agent agent-a --file contracts/intake-triage/instances/2026-12-12-intake-triage-002.yaml
  Contract '2026-12-12-intake-triage-002' ended: completed

# The whole workspace passes: contracts, receipts, topology, trust, claims and the merge brief.
$ python3 tools/hive-check.py all .
  OK: contracts/germination-report/instances/2026-12-03-germination-report-001.yaml: status completed, proposal computable, close-out verdict TRUNCATED
  OK: contracts/intake-triage/instances/2026-12-01-intake-triage-001.yaml: status completed, proposal computable, close-out verdict CONFIRMED
  OK: contracts/intake-triage/instances/2026-12-12-intake-triage-002.yaml: status completed, proposal computable, close-out verdict CONFIRMED
  OK: contracts/rule-change/instances/2026-12-04-label-rule-change-001.yaml: status completed, proposal computable, close-out verdict FALSIFIED
  OK: reviews/2026-12-04-label-rule-change-001.md: 3 decision points, a 'can skip' note on each, a global skip-list
  OK: topology: 7 unit(s) in 1 domain(s) match their declared states
  OK: claims: 4 contract(s) have unique ids; 4 run log(s) show no double claim
  OK: workspace seed-library: 4 contract(s) checked
  INFO: knowledge/germination-rates.md: tier=machine-confirmed, fresh
  INFO: knowledge/label-rule.md: tier=unverified, fresh
  INFO: knowledge/seed-storage-guidelines.md: tier=human-reviewed, fresh
  RESULT: PASS

# Break it on purpose: a lot's status field says inbox while its folder says accepted.
$ python3 tools/hive-check.py all .
  FAIL: artifacts/seed-donations/accepted/lot-0101/unit.md: status field 'inbox' disagrees with the folder 'accepted'
  RESULT: FAIL

# A flagged contract needs its brief. Remove it and the gate closes.
$ python3 tools/hive-check.py all .
  FAIL: contracts/rule-change/instances/2026-12-04-label-rule-change-001.yaml: flagged contract (human_review_required: true) is completed but reviews/2026-12-04-label-rule-change-001.md does not exist
  RESULT: FAIL

# Staleness is a comparison, not a judgement. Look at the knowledge documents as they will be in 2040.
$ python3 tools/hive-check.py trust knowledge --now 2040-01-01T00:00:00Z
  FAIL: knowledge/germination-rates.md: stale (stale_after 2035-06-01T00:00:00Z <= now 2040-01-01T00:00:00Z); re-check it
  FAIL: knowledge/label-rule.md: stale (stale_after 2035-01-01T00:00:00Z <= now 2040-01-01T00:00:00Z); re-check it
  FAIL: knowledge/seed-storage-guidelines.md: stale (stale_after 2035-01-01T00:00:00Z <= now 2040-01-01T00:00:00Z); re-check it
  INFO: knowledge/germination-rates.md: tier=machine-confirmed, stale
  INFO: knowledge/label-rule.md: tier=unverified, stale
  INFO: knowledge/seed-storage-guidelines.md: tier=human-reviewed, stale
  RESULT: FAIL

# Back to normal.
$ python3 tools/hive-check.py all .
  RESULT: PASS
```

## What the transcript shows

- The proposal was fixed before the run; the close-out is checked against it.
- A second claimant is refused by the lock, not by politeness.
- "Done" without evidence is refused; "done" with a citation that does not resolve is refused; a citation that
  resolves is accepted.
- A field that disagrees with its folder, a missing merge brief and an expired fact each fail with a message that
  names the problem.

## What it does not show

- That the cited line really supports the claim. The script checks that the place exists; whether it states the
  claim is a reviewer's job. Experiment E3 (control) shows an executor that misroutes a lot and still passes the
  checks.
- A real agent. The commands are typed by a script, exactly as an agent would run them.
