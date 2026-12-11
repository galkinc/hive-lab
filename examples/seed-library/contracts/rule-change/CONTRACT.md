# CONTRACT: rule-change

## Purpose

Test a proposed change to a library rule on a small sample before the rule is adopted.

Rule changes rewrite how the workspace works, so every instance is flagged: `human_review_required: true`.
A completed instance needs `reviews/<contract-id>.md` with a "What to decide in 5 minutes" section, and the human's
decision is written to `journal/decisions/` before the merge.

## Algorithm

1. Claim with the human's go-ahead (`--human-ok`).
2. Apply the proposed rule to the sample only. Do not change the live rule.
3. Measure against the pre-registered threshold and close out. A FALSIFIED result is a normal outcome.
4. Write the brief: decisions phrased as choices, a can-skip note on each, one global skip-list.

## Forbidden

- Do not adopt the rule inside the contract. Adoption is a separate decision by the human.
- Do not touch lots outside the sample.

## Pre-registration defaults

- Typical budget: 1 agent hour, 10 human minutes.
- `human_review_required: true` always.