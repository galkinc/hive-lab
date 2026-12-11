# OKF trust and staleness: the seam with Hive

> Snapshot written on 2026-12-11 from public sources read on that day. This note is immutable; later findings go in
> a new dated folder. Statements that go beyond the sources are marked **inference**.

## Question

Agents write documents that other agents later rely on. How should a coordination layer record who wrote a
document, whether anyone confirmed it, and when it must be re-checked, without inventing a new format?

## What OKF is

The Open Knowledge Format (OKF) is a specification for representing knowledge as a directory of Markdown files with
YAML frontmatter. Its only always-required field is `type`. It was introduced by Google Cloud in June 2026 and
published first in the `GoogleCloudPlatform/knowledge-catalog` repository; with v0.3 the specification moved to a
standalone organisation, `open-knowledge-format`, so that cross-organisation collaboration is easier [1][2][3].
The `knowledge-catalog` repository carries a disclaimer that its contents are not an official Google product [4].
This repository uses the v0.3 specification text [1].

## The three fields Hive uses

All three are optional in OKF, and their absence has a meaning: an unverified concept is distinguishable from a
verified one, but is never rejected [1, section 5].

- **`generated: { by, at }`** records how the current content was made. `at` is the time of the last meaningful
  change; a trivial edit (formatting, link repair) does not change it [1, section 5.2].
- **`verified: [{ by, at }]`** records who or what confirmed the content. A single mapping is allowed in place of a
  list. An event lacking `by` or `at` is ignored [1, section 5.2].
- **`stale_after`** is an absolute instant. A concept is stale when `now >= stale_after`. A date-only value means the
  start of that day in UTC. Empty or null equals absent. A value that cannot be parsed must not be treated as fresh [1, sections 5, 5.5].

From these, a consumer computes a **trust tier** [1, section 5.3]: a verification event counts only if its `at` is
not earlier than `generated.at`; with no current event the concept is *unverified*; with current events from
non-human actors only it is *machine-confirmed*; with a current event from a `human:` actor it is *human-reviewed*.
Actors are `<producer>/<version>` for tools or `<scheme>:<id>`; `human:`, `team:` and `process:` are defined, and only
`human:` earns the top tier because a team name does not say which person checked [1, section 7][3]. Tiers are
advisory signals, not access control.

The practical consequence, stated in the v0.3 announcement [3]: if a person signs off and an agent later rewrites the
text, the tier drops automatically, because the sign-off predates the change.

## How Hive uses it

- Hive keeps **process state** (which contract is claimed, which lot is accepted) in contracts, folders and validated
  fields. It uses OKF fields only for **knowledge documents**, in `knowledge/`: facts that can expire and documents
  that machines write.
- `hive-check trust` implements the rules above exactly, including date-only `stale_after` values, and prints each
  document's tier. `hive-check all` fails a workspace that holds a stale or malformed document.
- The decision recorded for this seam: `generated` and `verified` on machine-generated artifacts, `stale_after` on facts.

## What Hive does not adopt

- The `sources` provenance family, per-claim footnotes, bundle `index.md` and `log.md`, and Attested Computation. A
  Hive close-out row cites a place in the workspace (`path:N`) instead; it plays a role similar to provenance but is
  a different mechanism.
- OKF's `status` field (`draft | stable | deprecated`) is not used for process state. Hive contracts have their own
  `status`, defined in `pattern/claim-schema.md`.

## A naming collision to know about

Hive close-out rows carry `verified: true | false`: a mechanical statement that a citation resolves. OKF's `verified`
is a list of confirmation events by actors. They live in different files (contracts versus knowledge documents) and
mean different things. **Inference:** this is a source of confusion for readers who know OKF; the roadmap lists a
possible rename of the close-out field.

## Where Hive deliberately differs from its own predecessor

The private validator this one was distilled from rejected date-only `stale_after` values. The OKF specification
accepts them, so this repository follows the specification [1, section 5].

## What has been checked

Experiment E2 (`experiments/e2-okf-seam/`) compares the implementation with an independent oracle on 1000 random
documents and ten boundary cases: no disagreements. The oracle and the implementation share an author, so this shows
consistency, not correctness against the specification; a reader can check the boundary table against the sections cited.

## What has not been checked (open question Q1)

Whether the seam keeps a real workspace honest over weeks: who sets `stale_after`, how often a date is set wrongly,
and what a refresh contract costs. This note does not assess how widely OKF is adopted.

## Sources (accessed 2026-12-11)

1. Open Knowledge Format specification v0.3, `SPEC.md`: https://github.com/open-knowledge-format/open-knowledge-format
   (raw: https://raw.githubusercontent.com/open-knowledge-format/open-knowledge-format/main/SPEC.md)
2. Google Cloud blog, "How the Open Knowledge Format can improve data sharing" (introduction of OKF, June 2026):
   https://cloud.google.com/blog/products/data-analytics/how-the-open-knowledge-format-can-improve-data-sharing
3. Google Cloud blog, "Introducing OKF v0.3" (trust tiers that follow agent edits; move to a standalone organisation):
   https://cloud.google.com/blog/products/data-analytics/introducing-okf-v0-3
   and "OKF v0.2 adds trust signals": https://cloud.google.com/blog/products/data-analytics/okf-v0-2-adds-trust-signals
4. `GoogleCloudPlatform/knowledge-catalog` repository (original home; disclaimer): https://github.com/GoogleCloudPlatform/knowledge-catalog
