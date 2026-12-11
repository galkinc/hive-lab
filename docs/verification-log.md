# Verification log

Recorded runs of this repository's own checks. An entry is never edited after it is committed; a new run is a new
entry. Each entry says what was run, where, and what happened, so a claim in the README can be traced to a run.

## 2026-12-11, commit b2518c1 (before release)

- **Machine:** one Windows 11 computer. Shell: sh and ash 5.3 from Git for Windows 2.56.1. This says nothing about
  Linux, macOS, dash or BSD tools; a CI workflow for Linux and macOS is configured and had **not run** at the time of this entry.
- **Interpreters:** Python 3.14.7 and Python 3.9.25. Both were used for every command below.

| Command | Python 3.14.7 | Python 3.9.25 |
| :-- | :-- | :-- |
| python -m unittest discover -s tools/tests -p "test*.py" | 91 tests; the 2 documentation tests failed only because this log did not exist yet, and pass with it | same |
| python tools/hive-check.py selftest | 232 of 232 cases | 232 of 232 cases |
| python tools/hive-check.py all examples/seed-library | RESULT: PASS | RESULT: PASS |
| sh scripts/test-leak-sweep.sh | 25 passed, 0 failed | 25 passed, 0 failed |
| sh scripts/test-setup.sh (clean clone of the committed repository) | 52 passed, 0 failed | 52 passed, 0 failed |
| sh scripts/test-update.sh (local bare repository with two release tags) | 36 passed, 0 failed | 36 passed, 0 failed |
| sh scripts/run-experiments.sh (E4 with 100 rounds) | RESULT: PASS | RESULT: PASS |
| sh scripts/demo.sh | completed | completed |

What this run did **not** cover: any other operating system, shell or Python version; any network file system; any real
agent harness; the CI workflow itself.

A defect found by this run: an f-string that is only valid from Python 3.12 made the package unimportable on Python 3.9.
It was fixed in the commit that precedes this entry.