# Validator reference: hive-check and hive-run

Both tools use only the Python 3.9+ standard library. They live in `tools/` and are copied into every
workspace by `scripts/setup.sh`.

## Exit codes and output

| Exit | Meaning |
| :-- | :-- |
| 0 | PASS |
| 1 | FAIL (a check found a problem; or `hive-run` refused the action) |
| 2 | usage or input error (missing file, bad option) |

The last line of `hive-check` output is always `RESULT: PASS` or `RESULT: FAIL`. Problems print as
`FAIL: <where>: <what>`. `OK:` lines say what passed, `INFO:` lines carry per-item facts that are not verdicts
(such as a document's trust tier), and `NOTE:` lines are advice (a draft that is not ready yet, a claim without a lock).

## hive-check

```text
python3 tools/hive-check.py <command> [args]
```

| Command | Checks |
| :-- | :-- |
| `contract <file>` | all top-level fields, status consistency, the proposal (pre-registration), the close-out of a completed contract, no `tmp/` or private references, no `replace-me` placeholders. PASS on a `draft` means it may become `ready`. |
| `transition <old> <new>` | the status edge is allowed; `id`, `type` and the proposal are unchanged after `draft`; the claim fields do not change after the claim |
| `closeout <file>` | only the close-out block, as a merge gate: every row verified, citations resolve, verdict consistent with the rows |
| `receipt <file>` | fields, ISO date, no status field, every attached artifact exists |
| `topology [workspace]` | every domain's folders against its `RULES.md`; a unit's `status` field against its folder; a unit in two states; receipts in receipt states |
| `trust <paths...>` | OKF v0.3 trust tier and staleness; `--now`, `--min-tier`, `--require-generated` |
| `brief <file or ->` | the "What to decide in 5 minutes" section |
| `claims [workspace]` | double claims, orphan locks and mismatches between logs and contract files |
| `all [workspace]` | everything above over a workspace; a draft that is not ready yet is a NOTE |
| `selftest [--report]` | the built-in fixture suite (valid and invalid cases for every check) |

Drafts are excused only while they are pristine (no claim, no error, no close-out); a draft that fails is then a NOTE.
Contract instances must be `.yaml` files whose `type` equals their folder; loose files in a state folder are refused.
Workspace conventions `all` relies on: `contracts/<type>/CONTRACT.md`, `contracts/<type>/instances/<id>.yaml`,
`artifacts/<domain>/RULES.md`, `knowledge/`, `reviews/<contract-id>.md`, `logs/`, `tmp/contracts/`.

## What the validator cannot check

The checks decide **computability**, not meaning. The following stay with a reviewer, a person or a
different agent run:

- whether the hypothesis names a metric that matters;
- whether the threshold really separates success from failure;
- whether a stop event or a falsification condition is truly observable;
- whether a close-out citation **states** the claim (the script only checks that the place exists);
- whether a decision point in a brief is a real choice.

## hive-run

```text
python3 tools/hive-run.py start  --contract <id> --agent <name> [--file <instance.yaml>] [--human-ok]
python3 tools/hive-run.py end    --contract <id> --agent <name> [--file <instance.yaml>] [--status success|error --error "<line>"]
python3 tools/hive-run.py status --contract <id>
```

`start` takes the lock (`tmp/contracts/<id>/.inprocess`, exclusive create) and appends to
`logs/<id>.jsonl`. With `--file` it also checks the contract, requires `status: ready`, requires `--human-ok`
for flagged contracts, and rewrites `status`, `claimed_by` and `claimed_at`. `end` validates the would-be
contract before it completes it and keeps the lock when the check fails. See `pattern/concurrency.md` for
the scope and limits of the lock.

## Where it differs from the private predecessor

The validator was distilled from a stricter, project-specific one. Two deliberate differences:

- `trust` follows OKF v0.3: a date-only `stale_after` is accepted and means the start of that day in UTC.
- Contracts carry a generic budget (`agent_hours` and `human_minutes` required, any extra numeric ceiling
  allowed) instead of project-specific quota keys.
