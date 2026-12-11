# Example: Seed Library (fictional)

A neighbourhood seed library, invented for this repository. Every name, lot, number and quote in it is made up.
It exists to show, in five minutes of reading, how contracts, validators and merge gates fit together.

## The shape

```text
contracts/<type>/CONTRACT.md        what each kind of work does and forbids
contracts/<type>/instances/*.yaml   pre-registered contracts and their close-outs
artifacts/seed-donations/           lots as folders; the folder is the state
knowledge/                          facts with trust and freshness fields
evidence/<contract-id>/             what each close-out cites
reviews/<contract-id>.md            the merge brief for the one flagged contract
journal/decisions/                  the human's decision, written before acting
logs/                               run logs written by hive-run
```

## Tour in five steps

1. **See the whole check pass** (from the repository root):

   ```sh
   python3 tools/hive-check.py all examples/seed-library
   ```

2. **Read one contract end to end:** `contracts/intake-triage/instances/2026-12-01-intake-triage-001.yaml`.
   The `proposal` block was written before the run (hypothesis, expected delta with its basis, threshold,
   falsification condition, stop rule, evidence paths, budget). The `closeout` block says what happened, with
   citations that the validator resolves.

3. **See that a negative result is a result.**
   `contracts/rule-change/instances/2026-12-04-label-rule-change-001.yaml` is `FALSIFIED`; its evidence verified,
   so it merges. `contracts/germination-report/instances/2026-12-03-germination-report-001.yaml` is `TRUNCATED`: the
   tool quota ran out before the hypothesis was tested, so it is not recorded as refuted. It says when it can resume.

4. **See the human gate.** Only the rule change is flagged (`human_review_required: true`). It needs
   `reviews/2026-12-04-label-rule-change-001.md` (three decisions phrased as choices, a can-skip note each, one global
   skip-list) and the decision in `journal/decisions/`. Delete the review file and re-run step 1 to watch it fail.

5. **See trust and freshness.** `python3 tools/hive-check.py trust examples/seed-library/knowledge` prints one tier per
   document: human-reviewed, machine-confirmed, unverified. Add `--now 2040-01-01T00:00:00Z` to see every document go stale.

## Break it on purpose

Copy the directory and try one of these; each makes `hive-check all` fail with a message that names the problem:

- change `status: accepted` in `artifacts/seed-donations/accepted/lot-0101/unit.md` to `status: inbox` (field disagrees with folder);
- delete `receipt.yaml` from a lot in `accepted/`;
- set `verified: false` on a close-out row (merge gate);
- change a citation to a line that does not exist;
- duplicate the `start` line in a file under `logs/` (a double claim);
- edit the `stale_after` of a knowledge document into the past.

`scripts/demo.sh` does some of this automatically in a temporary copy and prints a transcript.

## What this example does not show

- A live agent run. The files are fixtures written to match what `hive-run` produces. `scripts/demo.sh` runs the real
  `hive-run` and `hive-check` against a temporary copy.
- Scripts (reader, processor, finalizer). A live domain would have them; the data here is fixed.
- Anything about real performance. The numbers are invented for the illustration.
- The `stale_after` dates in `knowledge/` are set in 2035 so the example stays green for years; the example will start to report stale documents from 2035-01-01. Use `--now` to see staleness earlier.
