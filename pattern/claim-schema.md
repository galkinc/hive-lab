# Claim schema: the contract instance

> The task object an agent claims. One YAML file per instance at
> `contracts/<type>/instances/<id>.yaml`, committed to git, named after its `id`.
> Template: `pattern/templates/contract-instance.yaml`. Checked by `hive-check contract`.

## Lifecycle

```text
draft -> ready -> claimed -> completed
  |        |         \-----> failed (error recorded)
  \--------\-> failed (error starts with "cancelled before claim")
```

- `draft -> ready` happens when `hive-check contract <file>` passes. The proposal is pre-registered.
- `ready -> claimed` is `hive-run start`: it takes the lock, then records `claimed_by` and `claimed_at`.
- `claimed -> completed | failed` is `hive-run end`: it validates the would-be file first and refuses
  to complete a contract whose close-out does not pass.
- After `draft`, the proposal, `human_review_required`, `input` and `output` are frozen; a `completed` or `failed`
  contract is final and no field may change. `hive-check transition <old> <new>` enforces this (flipping the review
  flag after the fact would remove the review gate).
- Instance files must be named `<id>.yaml` inside `contracts/<type>/instances/`, and `type` must equal the folder name.

## Top-level fields

| Field | Type | Rule |
| :-- | :-- | :-- |
| `id` | kebab-case string | equals the file name without `.yaml` |
| `type` | kebab-case string | names the folder `contracts/<type>/` |
| `status` | `draft \| ready \| claimed \| completed \| failed` | consistent with the fields below |
| `claimed_by` | string or null | null until claimed; the agent name afterwards |
| `claimed_at` | ISO 8601 timestamp with UTC offset, or null | date-only is refused |
| `error` | string or null | required for `failed`, null otherwise |
| `human_review_required` | boolean, required | write `true` unless the contract is cheap and repeatable; see `merge-gates.md` |
| `input`, `output` | mapping (may be `{}`) | no `tmp/` and no private-artifact references |
| `proposal` | mapping | pre-registration, see below |
| `closeout` | mapping | present for `completed`, optional for `failed`, absent before |

Status consistency: `draft` and `ready` have no claim, no error and no close-out. `claimed` has a claim
and no close-out. `completed` has a claim, no error and a verified close-out. `failed` has an error;
it also has a claim unless the error starts with `cancelled before claim`.

## Proposal (pre-registration)

| Field | Meaning | What the script checks |
| :-- | :-- | :-- |
| `hypothesis` | a falsifiable statement, or an explicit deliverable | non-empty string |
| `expected_delta` | what you expect, as a number plus where the number comes from | a finite number and a non-empty `basis` |
| `threshold` | the value that separates success from failure | present and non-empty |
| `falsification_condition` | an observable event that would refute the hypothesis | non-empty string |
| `stop_rule` | early-exit triggers, each `event -> action` | each entry has text on both sides of `->` |
| `evidence_paths` | where the proof will live, declared before the run | non-empty list of workspace-relative paths, none under `tmp/` or private; a path ending in `/` declares a folder |
| `budget` | numeric ceilings (`agent_hours` and `human_minutes` required) | every value finite and `>= 0` |
| `priorities` | optional `priority_human` and `priority_auto` mappings | mappings only |

The script checks that each field is **computable**. It cannot judge whether the hypothesis names a real
metric, whether the threshold really separates success from failure, or whether the stop event is
observable. That reading belongs to a reviewer (a person, or a different agent run).

## Close-out

```yaml
closeout:
  verdict: CONFIRMED            # CONFIRMED | FALSIFIED | TRUNCATED
  resume: false                 # required for TRUNCATED; resume: true also needs resume_after
  dod:
    - field: hypothesis         # one row per claimed field; the hypothesis row is mandatory
      observed: "..."
      delta_vs_expected: "..."
      result: PASS              # PASS | FAIL | UNTESTED | DESCOPED
      evidence_citation: "evidence/report.md:3"
      verified: true
```

Consistency the script enforces: `CONFIRMED` needs the hypothesis row `PASS` and no `FAIL` row;
`FALSIFIED` needs it `FAIL`; `TRUNCATED` needs it `UNTESTED` or `DESCOPED`, a `resume` flag, and for
`resume: true` the observable `resume_after` condition with its source of record. Every citation must
resolve inside the workspace, and each one must point into a pre-registered `evidence_paths` entry (never into
`tmp/` or a private artifact). A `completed` contract needs every row `verified: true`; if a row cannot be
verified, the contract stays `claimed`.

`verified` is the mechanical question. The script checks that the cited place **exists**; whether the cited text
actually **states the claim** is something the author must check before writing `verified: true`, and a reviewer
re-checks. The script cannot tell a true claim from a false one (experiment E3, control C, shows a falsely successful
run passing every check). `verdict` is the epistemic question ("what happened to the hypothesis?"). A refuted
hypothesis with verified evidence is a good close-out.

## Claim protocol

1. Claim only when `status: ready`. Use `hive-run start`; do not edit the claim fields by hand.
2. If `human_review_required: true`, have the human's explicit go-ahead first (`--human-ok`). The flag is a
   convention: any process can pass it (see `merge-gates.md`, "Limits").
3. One contract instance has exactly one writer. A second `start` on a held contract is an error, not a race
   to win (see `concurrency.md`).
4. On failure, `hive-run end --status error --error "<one line>"`. A failed instance is a repair ticket,
   not a lost run.
5. Chaining: create the downstream instance from the template, or leave it for the human. Never create an
   instance for work you cannot do.

## Example: a completed contract

<!-- example:completed -->
```yaml
id: sort-intake-001
type: sort-intake
status: completed
claimed_by: agent-a
claimed_at: "2026-12-02T10:00:00Z"
error: null
human_review_required: false
input:
  items: "artifacts/intake/inbox"
output:
  report: "evidence/report.md"
proposal:
  hypothesis: "A scripted intake sorts the 10 sample items with 0 misroutes"
  expected_delta:
    misroutes: 0
    basis: "a prior hand-sorted run of the same 10 items"
  threshold: "0 misrouted items out of 10"
  falsification_condition: "any item lands in the wrong state folder"
  stop_rule:
    - "agent budget exhausted -> stop and close out as TRUNCATED"
  evidence_paths:
    - "evidence/report.md"
  budget:
    agent_hours: 1
    human_minutes: 0
closeout:
  verdict: CONFIRMED
  dod:
    - field: hypothesis
      observed: "10 of 10 items routed to the expected folder"
      delta_vs_expected: "0 misroutes observed vs 0 expected"
      result: PASS
      evidence_citation: "evidence/report.md:3"
      verified: true
```

## Example: a contract stopped early

<!-- example:truncated -->
```yaml
id: sort-intake-002
type: sort-intake
status: completed
claimed_by: agent-a
claimed_at: "2026-12-03T10:00:00Z"
error: null
human_review_required: false
input:
  items: "artifacts/intake/inbox"
output:
  report: "evidence/report.md"
proposal:
  hypothesis: "The same intake handles 200 items in under 1 agent hour"
  expected_delta:
    agent_hours: 1
    basis: "the 10-item run took 0.04 agent hours"
  threshold: "at most 1 agent hour for 200 items"
  falsification_condition: "the run needs more than 1 agent hour"
  stop_rule:
    - "provider rate limit reached -> stop and close out as TRUNCATED"
  evidence_paths:
    - "evidence/report.md"
  budget:
    agent_hours: 1
    human_minutes: 0
closeout:
  verdict: TRUNCATED
  resume: true
  resume_after: "the provider rate limit resets (source: the provider's usage page)"
  dod:
    - field: hypothesis
      observed: "stopped after 31 items when the rate limit was reached"
      delta_vs_expected: "not measured; the hypothesis was not tested"
      result: UNTESTED
      evidence_citation: "evidence/report.md#Details"
      verified: true
```
