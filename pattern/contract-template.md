# CONTRACT.md: contract type specification (template)

> Copy to `contracts/<type>/CONTRACT.md`, one per kind of work. Fill every `<...>`.
> Keep the Forbidden list even when it feels obvious: it is the written memory of failures you have seen.
> The generic rules live in `AGENTS.md`; a type spec adds to them and never overrides them.

## Purpose

<One sentence: what this type of contract does.>

The agent decides <the semantic part: classify, score, draft, judge>. Scripts do everything else:
file operations, normalisation, routing and state transitions. You decide; scripts act.

## Execution context

- Working directory: `<workspace root>`
- Input: `<path or pattern of the raw batch source>`
- Batch size: `<N items at most>`

## Scripts (black boxes: run them, never read or edit them)

- Reader: `<scripts/read-batch ...>` extracts a bounded batch and prints previews only.
- Processor: `<scripts/process ...>` consumes the decisions file and does all routing.
- Finalizer: `<scripts/finalize ...>` performs folder transitions and snapshots before bulk changes.

## Working files

`tmp/<contract-id>/` holds every intermediate file of a run. Nothing outside it may be created.

## Algorithm

1. Claim the contract: `python3 tools/hive-run.py start ...` (see AGENTS.md).
2. Run the reader: `<exact command>`.
3. Read only the previews. Decide one item at a time, each in isolation.
4. Write the decisions as JSON to `tmp/<contract-id>/decisions.json`: `<schema>`.
5. Run the processor: `<exact command>`.
6. Run the finalizer: `<exact command>`.
7. Verify: `<what to check, ideally a command with an exit code>`.
8. Write a receipt for every unit that reached a receipt state.
9. Add the close-out block, then `python3 tools/hive-run.py end ...`.

Process at most one batch per session. The scheduler starts the next session.

## Pre-registration defaults for this type

Fill these in once per type so each instance only has to state its own numbers.

- Typical `budget`: `<agent_hours, human_minutes, and any metered pool with its own number>`
- Typical `stop_rule`: `<observable event -> action>`
- `human_review_required` is `true` when: `<the irreplaceable resource or rule change this type touches>`

## Forbidden

- Do not read, modify or "fix" script source.
- Do not create helper scripts or files outside `tmp/<contract-id>/`.
- Do not move artifact folders or write receipts by hand when the finalizer owns them.
- Do not process more than `<N>` items or more than one batch per session.
- Do not let one item's evaluation influence another.
- Do not invent facts that are not in the input; leave unknowns as `unknown`.
- Do not add a refactoring row to the close-out. A refactor is its own contract.
- <Domain-specific prohibitions from observed failures.>

## Required

- Every decision is traceable: `<the evidence recorded in decisions.json>`.
- Every transitioned unit ends with a receipt (where the domain requires one).
- <Domain-specific honesty rules, formats and accept/reject thresholds.>

## Completion criteria

- All items of the batch are in `<output folder>` or explicitly deferred with a reason.
- `tmp/<contract-id>/decisions.json` exists and matches the schema.
- `python3 tools/hive-check.py all .` passes.
- The contract is `completed` with a verified close-out, or `failed` with an error.
- `ls -R` of the target folder shows the new state without opening any file.
