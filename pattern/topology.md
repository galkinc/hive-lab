# Topology: where state lives

> One domain, one lifecycle, one tree. If a stranger cannot understand the workflow from the tree
> alone, fix the folders, not the dashboard.

## Skeleton

```text
artifacts/
  <domain>/
    RULES.md            frontmatter declares states, terminal states, transitions, receipt states
    inbox/              units waiting for the first contract
    <accepted>/         passed review
    <rejected>/         filtered out; kept, never deleted
    <done>/             lifecycle complete; receipt required
    <unit>/             (inside a state folder) one folder per unit of work
knowledge/              documents with trust and freshness fields (OKF v0.3)
reviews/                merge briefs, one per flagged contract
journal/                decisions, discoveries, ideas: one entry per file
logs/                   run logs from hive-run
snapshots/              copies taken before bulk changes
```

`hive-check topology` reads the `RULES.md` frontmatter of each domain and checks the tree against it. **Enforced:**
every folder in the domain is a declared state; a unit exists in exactly one state; a `unit.md` `status` field equals its
folder; units in `receipt_required_in` states carry a valid receipt; no loose files sit in a state folder.
**Only syntax-checked:** `terminal` and `transitions` (their entries must name declared states). The checker sees one
snapshot, not history, so it cannot tell whether a unit reached its folder through a declared transition; that is
what git history and review are for.

```yaml
states: [inbox, accepted, rejected, done]
terminal: [rejected, done]
transitions: ["inbox -> accepted", "inbox -> rejected", "accepted -> done"]
receipt_required_in: [done]
```

## Rules

1. **One folder is one unit of work in one state.** A unit exists in exactly one state folder.
2. **A move is the transition.** Moving the folder changes the state; nothing else counts.
3. **Every state folder is declared.** A folder in a domain that `RULES.md` does not list is an error.
4. **Terminal states get receipts** where `receipt_required_in` says so.
5. **Rejected is not deleted.** Filtered-out units stay inspectable, with the reason inside the unit folder.
6. **Raw inputs are never mutated.** Contracts read copies or previews.
7. **Snapshot before bulk moves**, to `snapshots/`.
8. **Keep the vocabulary small.** `inbox -> accepted | rejected -> done` covers most domains; anything
   more exotic needs a sentence of justification in `RULES.md`.

## State as folder, or state as field

Both are allowed. The decision is per domain, and it is a trade-off, not a doctrine.

| | State as topology (folder) | State as a frontmatter field |
| :-- | :-- | :-- |
| Honesty | the move is the gate; a unit cannot be "done" without being in `done/` | a field can say anything |
| Cost at scale | moves create diff noise and break links when files number in the hundreds | an edit to one line |
| Readability | `ls -R` tells the story | needs a query over files |
| Failure mode | a half-finished move (unit in two states) | field and reality drift apart |
| Guard | `hive-check topology` flags a unit in two states or an undeclared folder | `hive-check topology` flags a `unit.md` whose `status` disagrees with its folder |

Guidance, stated as a preference and not as a measured result:

- Prefer the folder when there are few units and the move itself should act as the gate (a human or a
  script must do something deliberate to advance a unit).
- Use a field when N is large, units are read often and rarely moved, or links to the files must stay stable.
- Never let the field be the only record without a script that checks it. A field nothing validates is a
  source of lies.

How well this scales is an open question (see `experiments/experiment-log.md`, Q3). What has been
measured so far is only that the guard catches the planted disagreements (E5), not what either option
costs in a large workspace.

## Journal layer

Long-lived reasoning goes in `journal/`, one entry per file, named `<YYYY-MM-DD>-<slug>.md`:

- `decisions/`: what was decided, by whom, why. A human decision made in conversation is written down
  **before** the agent acts on it. No entry, no action.
- `discoveries/`: things learned that change how the workspace should work.
- `ideas/`: candidates that are not yet contracts.

One entry per file avoids merge conflicts between agents that write at the same time. Templates:
`pattern/templates/decision-entry.md`.

## Knowledge documents

Facts that can expire live in `knowledge/` as Markdown with OKF v0.3 frontmatter: `generated` and
`verified` on machine-written documents, `stale_after` on facts. `hive-check trust knowledge/` lists what
needs re-checking and prints each document's trust tier (unverified, machine-confirmed, human-reviewed).
Tiers are advice to the reader, never access control.
