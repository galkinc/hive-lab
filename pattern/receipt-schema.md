# Receipt schema

> A receipt records what happened to one unit of work. It is written by the agent that completed the
> contract, inside the unit folder, when the unit reaches a state the domain lists under
> `receipt_required_in`. Template: `pattern/templates/receipt.yaml`. Checked by `hive-check receipt`
> and, for every unit in a receipt state, by `hive-check topology`.

## Fields

| Field | Type | Rule |
| :-- | :-- | :-- |
| `date` | ISO 8601 date or date-time | not free text |
| `ref` | kebab-case string | the unit's name |
| `contract` | kebab-case string | the id of the contract that moved the unit |
| `agent` | string | who completed the contract |
| `notes` | string, optional | facts, one or two sentences |
| `attached_artifacts` | mapping name -> path, non-empty | every path must exist |

## Rules

1. **No status field.** The folder is the state. A receipt with `status` fails the check.
2. **Paths.** `./file` is relative to the unit folder; any other path is relative to the workspace root.
   No absolute paths, no `..`, no `tmp/`.
3. **Record every artifact that was actually attached.** The receipt is a historical record, not a plan.
4. **Private artifacts** (`.private/` folders, `p-` files) may appear only as `./` paths inside the unit
   folder, because the receipt itself is local to the unit.
5. **Do not edit a receipt you did not write**, except to fix an error, and say so in the commit message.
6. **Unfilled templates fail.** Any value containing `replace-me` is refused.

## Where the shape comes from

Use the contract's own receipt template if the type spec defines one. Otherwise use this schema. If neither
fits, ask the human; never invent a shape.

## Example

<!-- example:receipt -->
```yaml
date: 2026-12-02
ref: unit-b
contract: sort-intake-001
agent: agent-a
notes: "routed by the finalize script; no manual moves"
attached_artifacts:
  output: "./output.md"
  evidence: "evidence/report.md"
```
