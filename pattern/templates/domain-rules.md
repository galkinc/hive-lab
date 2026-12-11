---
states: [inbox, accepted, rejected, done]
terminal: [rejected, done]
transitions:
  - "inbox -> accepted"
  - "inbox -> rejected"
  - "accepted -> done"
receipt_required_in: [done]
---
# Domain rules: replace-me

Copy to `artifacts/<domain>/RULES.md`. The frontmatter is machine-read by `hive-check topology`;
the prose below is for agents and people.

## States

- `inbox`: units waiting for the first contract.
- `accepted`: units that passed review and wait for the next contract.
- `rejected`: units filtered out. They are kept, never deleted, with the reason in the unit folder.
- `done`: units whose lifecycle is complete. A receipt is required.

## Transitions

Each transition names the contract type that performs it. Moving the unit folder IS the transition.

| From | To | Performed by contract type |
| :-- | :-- | :-- |
| inbox | accepted | replace-me |
| inbox | rejected | replace-me |
| accepted | done | replace-me |

## Unit folders

One folder per unit of work, named in kebab-case. An optional `unit.md` may carry a `status:` field;
if it does, it must equal the folder's state (`hive-check topology` enforces this).
