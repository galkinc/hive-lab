# CONTRACT: germination-report

## Purpose

Produce a germination-rate report for catalogue lots from a metered lookup tool and write it to `knowledge/germination-rates.md`
with trust fields.

The lookup tool has a quota. The budget therefore carries its own numeric ceiling (`lookups`), and the run checks the live
balance before each lookup. An unreadable balance counts as zero.

## Algorithm

1. Claim the contract.
2. Read the live lookup balance from its source of record. Stop if it is zero.
3. Look up one lot at a time; append the result to the report.
4. When the quota runs out, close out as `TRUNCATED` with `resume: true` and a `resume_after` condition that names where the
   quota reset time can be read.

## Forbidden

- Do not substitute a remembered balance for the live one.
- Do not record a half-finished run as FALSIFIED: an untested hypothesis is TRUNCATED.

## Pre-registration defaults

- Typical budget: 0.5 agent hours, 0 human minutes, 20 lookups.
- `human_review_required: false`.