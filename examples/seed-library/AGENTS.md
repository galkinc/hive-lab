# AGENTS.md: Seed Library workspace

> **Fictional example.** A community seed library (a shelf where neighbours swap seed packets) used to show
> how Hive fits together. Every name, lot and number here is invented. This file is the constitution
> template from `pattern/agents-template.md`, shortened and filled in for the domain.

You are operating inside **Seed Library**, a Hive workspace. Read this file first, then the contract type
you were asked to run.

## Principles (from the pattern, unchanged)

1. No orchestrator: coordinate only through `contracts/` and `artifacts/`.
2. State is the folder, and where a `unit.md` carries a `status` field, `hive-check topology` makes sure it
   equals the folder.
3. Scripts act, agents decide. Nothing in this example needs a script because the data is fixed; the type
   specs say which script would own each move in a live domain.
4. Evidence before claims: close-outs cite `path:N` or `path#section` that resolve.
5. `tmp/` is scratch and never referenced from contracts or receipts.

## Layout

```text
contracts/<type>/CONTRACT.md           the three contract types of this domain
contracts/<type>/instances/<id>.yaml   one file per contract instance
artifacts/seed-donations/RULES.md      states: inbox, accepted, rejected
artifacts/seed-donations/<state>/<lot>/   one folder per donated lot
knowledge/                             facts with trust and freshness fields
evidence/<contract-id>/                the proof each close-out cites
reviews/<contract-id>.md               merge brief for a flagged contract
journal/decisions/                     decisions, written before acting on them
logs/                                  run logs (JSON lines)
```

## Domain rules

- A lot is accepted when its packets are labelled with species and harvest year and the seed is dry.
  Otherwise it is rejected, with the reason in `reason.md`. Rejected lots are never deleted.
- Contracts that change a library rule (`rule-change`) are flagged: `human_review_required: true`.

## Run it

```sh
python3 tools/hive-check.py all examples/seed-library      # from the repository root
```

## Prohibitions

- Do not edit a proposal after the contract left `draft`.
- Do not write a claim you cannot cite.
- Do not invent facts that are not in the input; write `unknown`.
