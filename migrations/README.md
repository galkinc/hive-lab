# Migrations

`scripts/setup.sh` (and therefore `scripts/update.sh`) runs every `NNNN-<slug>.sh` here whose number is greater
than the workspace's recorded schema (`.hive/schema`), in order, before it replaces managed files. The highest
number in this folder is the schema of the release.

Rules for a migration:

- **Idempotent.** Running it twice must be the same as running it once.
- **Never touch files the user owns** (`AGENTS.md`, `RULES.md`, contracts, artifacts, knowledge). It may print
  notes that tell the user what to review.
- **Honour `HIVE_DRY_RUN=1`:** print what would change, change nothing.
- **Exit non-zero to abort.** `setup.sh` stops and leaves the workspace as it was before that migration.
- Environment: `HIVE_WORKSPACE`, `HIVE_SOURCE` (the release being installed), `HIVE_DRY_RUN`, `HIVE_FROM_SCHEMA`,
  `HIVE_TO_SCHEMA`. Output is shown to the user, so say what changed in plain words.

A pattern change that needs a migration is a pattern decision: state the motivation in the commit message and
add a line to `CHANGELOG.md`.
