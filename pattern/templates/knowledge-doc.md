---
type: Fact
description: "replace-me: one sentence on what this document asserts"
generated: { by: "replace-me/1.0", at: "2026-12-01T00:00:00Z" }
verified:
  - { by: "process:replace-me", at: "2026-12-01T00:00:00Z" }
stale_after: "2027-03-01T00:00:00Z"
---
# replace-me: title

Copy to `knowledge/<topic>.md`. The frontmatter follows Open Knowledge Format (OKF) v0.3.

- `generated` records who or what wrote the current content. Update `at` whenever the content changes meaningfully.
- `verified` records who or what confirmed it. A verification counts only if its `at` is not earlier than `generated.at`.
  Actors: `<producer>/<version>` for tools, `<scheme>:<id>` otherwise. A `human:<id>` actor makes the tier human-reviewed.
- `stale_after` is an absolute instant. The document is stale when now is at or after it.
  Omit the field when no review date is known. Do not invent one.

Check with `python3 tools/hive-check.py trust knowledge/`.
