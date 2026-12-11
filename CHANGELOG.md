# Changelog

Newest first. Dates are ISO 8601. A release is a git tag `vMAJOR.MINOR.PATCH` that matches the `VERSION` file.

## [1.0.0] - 2026-12-11

First public release. Pattern v1: the first public distillation of the pattern. The templates, the validator and the
lock were re-implemented in English from the author's earlier private versions; no private text or code is copied, and
everything here uses templates and synthetic data only.

### Added

- `pattern/`: constitution template, contract type template, claim schema, receipt schema, topology, concurrency,
  merge gates, harness neutrality, adoption playbook, and templates for every file the pattern asks you to write.
- `tools/hive-check.py`: a standard-library validator for contracts (pre-registration and status consistency), close-outs
  (the `verified` row predicate and the `verdict` are separate; `TRUNCATED` needs a resume flag), receipts, topology, OKF v0.3
  trust and staleness, merge briefs, double claims, and whole workspaces. `selftest` runs 200+ cases.
- `tools/hive-run.py`: a single-writer lock created with an exclusive file create, a JSON-lines run log, claim bookkeeping,
  and a human go-ahead gate for flagged contracts.
- `scripts/setup.sh` and `scripts/update.sh`: scaffold a workspace and bring it to the newest tagged release; managed files
  you modified are never overwritten (`<file>.hive-new` is written when the release changed them too); numbered migrations.
- `examples/seed-library/`: a fictional end-to-end workspace with a CONFIRMED, a TRUNCATED and a FALSIFIED contract.
- `experiments/`: experiments E1 to E5, their recorded results and the log of open questions.
- `prompts/`: drafts for three harness styles (not yet run against real harnesses).
- `research/`: two dated notes from public sources (OKF trust and staleness; human oversight).
- `scripts/leak-sweep.sh`, `scripts/demo.sh`, `scripts/run-experiments.sh` and tests for the shell scripts.
- CI for Linux and macOS (configured; first run pending at the time of this entry).

### Changed compared with the private v0 the pattern was distilled from

- State may live in a validated frontmatter field as well as in the folder; `hive-check topology` guards the field
  against the folder. v0 forbade status fields.
- Contracts are pre-registered (hypothesis, expected delta with its basis, threshold, falsification condition, stop rule,
  evidence paths, budget) and cannot be claimed until the validator passes.
- A close-out separates `verified` (mechanical, per row) from `verdict` (per contract). A contract stopped before its
  hypothesis was tested is `TRUNCATED`, never `FALSIFIED`.
- Flagged contracts need a brief with 3 to 5 decisions phrased as choices.
- The single-writer rule is enforced by a lock, not only stated.
- `generated` / `verified` / `stale_after` on knowledge documents follow OKF v0.3, including date-only `stale_after`.

### Found and fixed while testing

- E1 found four validator gaps (a boolean `threshold`, required budget ceilings that could be mappings, empty budget
  mappings, loosely typed `observed` values); each has a regression case.
- E4 found a Windows-only race in `hive-run start` (a replace racing with a reader left a stale lock); fixed with
  bounded retries and a guarded rollback.

- A review pass before release found further defects, all fixed with regression cases: `setup.sh` ignored the exit status
  of the validator self-test; `leak-sweep.sh --history` reported a pass outside a git repository and swallowed scan
  errors; `.hive/source` could record credentials from a remote URL; `update.sh` could delete itself when a stray
  environment variable was set and accepted option-like source URLs; `hive-run end` accepted another contract's file and
  an omitted `--agent`; `hive-run start` read the contract before taking the lock; a contract demoted to `draft`
  switched all its checks off; citations were not tied to the declared `evidence_paths`; `transition` did not freeze
  `human_review_required`, `input`, `output` or a finished contract; `.yml` instances and loose files in state folders
  were silently ignored; a non-UTF-8 run log crashed `claims`; `setup.sh` created a `.gitattributes` in existing projects.

### Known gaps

See the table in `README.md` and the open questions in `experiments/experiment-log.md`.
