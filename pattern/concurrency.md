# Concurrency: the single-writer rule

## The rule

One contract instance has exactly one writer at a time. Concurrent claiming of the same instance is
unsupported by design. A second claim attempt is an error to report, not a race to win.

## How it is enforced

`hive-run start` creates `tmp/contracts/<id>/.inprocess` with an exclusive create (`O_CREAT | O_EXCL`).
The file system picks one winner; every other process gets an error and exits 1 without touching the
contract file or the log. The lock holds the agent name and the start time. `hive-run end` releases it,
and only the holder can release it: `hive-run end` requires `--agent`, the agent must match the lock, and when `--file`
is given the file must carry the same contract id, be `claimed` by that agent, and pass `hive-check` as the result.
`start` takes the lock **before** it reads or writes anything, so a late claimant that read an old copy of the file
cannot overwrite a contract somebody else already finished. `end` writes its log entry before it releases the lock, so
the log never shows a double claim that did not happen.

Every start and end is appended to `logs/<id>.jsonl`. `hive-check claims` reads those logs and the lock
markers and reports:

- two `start` events without an `end` in between (a double claim),
- an `end` without a `start`,
- a stale lock on a contract that is not `claimed`,
- a `claimed_by` that differs from the agent in the log,
- two instance files with the same id.

## What this covers

Agents on **one host** sharing **one file system**, including agents from different harnesses started as
separate processes. The experiment E4 releases 8 processes together from a barrier, for 100 rounds with the status check active and 100
rounds with the lock as the only arbiter, and records how many win.

## What this does not cover

- **Distributed writers.** Agents on different machines sharing a synced folder or a git remote can both
  believe they hold a contract. Network file systems may not honour exclusive create. This is untested
  and listed as an open question.
- **A crashed holder.** Two cases. If a process dies after taking the lock but before the claim is recorded in
  the contract file, the lock is orphaned and `hive-check claims` reports a stale lock (E4 simulates this).
  If a holder dies *while working*, everything looks like a live holder: the lock, the log and the `claimed`
  status are all present, and nothing mechanical can tell the difference. Compare `claimed_at` with what you
  expect and ask the agent's operator. Releasing a lock is a human decision (delete the marker, record why in
  `journal/decisions/`). There is no automatic timeout, because guessing wrongly would create exactly the
  double claim the rule exists to prevent. `hive-run start` also rolls its own lock back if it fails before the
  claim is recorded, so an error in the tool itself does not leave an orphan.
- **Writers outside `hive-run`.** A contract claimed by editing the YAML by hand has no lock. The check
  prints a note for it; it cannot prevent it.
- **Concurrent edits to other files.** Different contracts may run in parallel because they write to
  different places. Two contracts that write the same file are a topology design error, not a lock problem.

## Why not something stronger

A lock server or a database would add the orchestrator the pattern avoids, and a dependency every
harness would have to speak. The accepted answer for v1 is the cheapest one that can fail loudly. Whether
the pattern needs more is decided by evidence from real parallel runs, which this repository does not yet have.
