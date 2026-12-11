---
states: [inbox, accepted, rejected]
terminal: [accepted, rejected]
transitions:
  - "inbox -> accepted"
  - "inbox -> rejected"
receipt_required_in: [accepted, rejected]
---
# Domain rules: seed donations (fictional)

A lot is one batch of seed packets donated at the same time. One folder per lot.

## States

- `inbox`: donated, not yet looked at.
- `accepted`: labelled with species and harvest year, seed is dry. A receipt is required.
- `rejected`: failed the acceptance rule. Kept, never deleted; `reason.md` says why. A receipt is required.

## Transitions

| From | To | Performed by contract type |
| :-- | :-- | :-- |
| inbox | accepted | intake-triage |
| inbox | rejected | intake-triage |

## Lot folders

Named `lot-<four digits>`. Each holds a `unit.md` whose `status` field must equal the folder (checked by
`hive-check topology`). Accepted and rejected lots also hold a `receipt.yaml`.
