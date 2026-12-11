# CONTRACT: intake-triage

Fictional example of a filled-in type spec (template: `pattern/contract-template.md`).

## Purpose

Move donated lots from `inbox` to `accepted` or `rejected` by the acceptance rule in `artifacts/seed-donations/RULES.md`.

The agent decides, for each lot, whether the packet labels carry species and harvest year and whether the seed is dry.
A script would perform the folder moves and write receipts; in this example the moves are already done.

## Execution context

- Input: `artifacts/seed-donations/inbox/`
- Batch size: 5 lots at most per session.

## Algorithm

1. Claim: `python3 tools/hive-run.py start --contract <id> --agent <name> --file <instance>`.
2. Read each lot's `unit.md` and decide in isolation: accept or reject, with the reason.
3. Hand the decisions to the processor script, which moves the folders and writes receipts.
4. Compare with the librarian's hand sort if the contract's hypothesis asks for it.
5. Add the close-out block and run `hive-run end`.

## Forbidden

- Do not move lot folders by hand; the processor owns the transition.
- Do not let one lot's decision influence another's.
- Do not invent a harvest year; write `unknown` and reject.

## Required

- Every rejected lot has a `reason.md`.
- Every moved lot has a receipt.

## Pre-registration defaults

- Typical budget: 0.5 agent hours, 0 human minutes.
- `human_review_required: false`.