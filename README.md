# hive-lab

[![ci](https://github.com/galkinc/hive-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/galkinc/hive-lab/actions/workflows/ci.yml)

**Hive is a harness-agnostic coordination layer for agents: a workspace structure, a contract format and a
validator, so that agents from different harnesses can work in one folder without talking to each other.**
It is not another harness.

The workspace is the only shared state. Work is defined by **contracts** that are written down before the run,
claimed by exactly one agent, and closed out with evidence that a script can check. Folders and a small set of
validated fields say what state everything is in. A human gate with a short, decision-shaped brief sits in front of
anything irreversible.

This repository is a distillation: domain-free templates, a mechanical validator, one synthetic example, a log of
experiments that tested the pattern, and the scripts to adopt and update it.

## Five-minute tour

You need `sh`, `git` and Python 3.9+ (on Windows: Git Bash or WSL). Nothing is installed; there are no dependencies.

```sh
git clone https://github.com/galkinc/hive-lab.git && cd hive-lab

sh scripts/demo.sh                                    # an agent says "done"; the validator disagrees, then agrees
python3 tools/hive-check.py all examples/seed-library # the fictional example workspace passes every check
python3 tools/hive-check.py selftest                  # 200+ valid and invalid cases for the validator
```

What to read next, in this order: [`docs/demo-5-minutes.md`](docs/demo-5-minutes.md) (the demo output, captured),
[`examples/seed-library/`](examples/seed-library/) (the example, with a guided tour),
[`pattern/claim-schema.md`](pattern/claim-schema.md) (the contract).

## Adopt it

```sh
sh scripts/setup.sh my-workspace        # layout, validator, templates, prompts; safe to re-run
cd my-workspace && python3 tools/hive-check.py all .
sh .hive/update.sh                      # later: pull the newest tagged release; files you changed are left alone
```

`update.sh` downloads a release and **runs that release's `setup.sh` and migrations with your rights**. Update only from a
source you trust (the URL is in `.hive/source`, stored without credentials), and consider pinning a release with
`--to vX.Y.Z`: git tags can be moved by whoever controls the source.

The walkthrough for a new domain is [`pattern/adoption-playbook.md`](pattern/adoption-playbook.md). Its time estimate
("one evening") is a target, not a measurement.

## How the pieces fit

```text
draft --(hive-check passes)--> ready --(hive-run start: lock + claim)--> claimed --(hive-run end)--> completed | failed
  pre-registered proposal          one writer, logged                 close-out with citations      verdict: CONFIRMED | FALSIFIED | TRUNCATED
```

| Piece | What it does | Where |
| :-- | :-- | :-- |
| Constitution | the rules every agent reads first | `pattern/agents-template.md` |
| Contract | pre-registered hypothesis, threshold, stop rule, budget, evidence paths | `pattern/claim-schema.md` |
| Close-out | observed values, citations, `verified` per row, a `verdict` per contract | `pattern/claim-schema.md` |
| Topology | the folder (or a validated field) is the state | `pattern/topology.md` |
| Validator | checks all of the above; exit code 0 or 1 | `tools/hive-check.py`, `docs/validator.md` |
| Lock | one writer per contract, logged | `tools/hive-run.py`, `pattern/concurrency.md` |
| Merge gate | flagged contracts need a brief of 3 to 5 decisions | `pattern/merge-gates.md` |
| Knowledge fields | `generated` / `verified` / `stale_after` following OKF v0.3 | `research/`, `tools/hivelib/trust.py` |
| Harness prompts | one self-contained prompt per harness | `prompts/`, `pattern/harness-neutrality.md` |

## What is in the repository

| Zone | Path | Contents |
| :-- | :-- | :-- |
| Pattern | `pattern/` | the domain-free distillate: constitution, contract and receipt schemas, topology, concurrency, merge gates, playbook, templates |
| Tools | `tools/`, `scripts/`, `migrations/` | validator, lock, setup and update scripts, demo, leak sweep, tests |
| Example | `examples/seed-library/` | one fictional end-to-end workspace |
| Experiments | `experiments/` | the experiment log and five runnable experiments with recorded results |
| Research | `research/` | dated, immutable notes from public sources |
| Prompts | `prompts/` | drafts for three harness styles, **not yet run** against the real tools |

## What is verified and what is not

Every empirical claim this README makes is in this table with its status (the definitions and the positioning above are not claims about results). "Verified here" means an experiment or test in this
repository reproduces it (`sh scripts/run-experiments.sh`); the evidence column says which.

| Claim | Status | Evidence |
| :-- | :-- | :-- |
| The contract validator accepts valid contracts and rejects single-field faults, except fields it deliberately leaves free-form | verified here | E1, `hive-check selftest` |
| Trust tier and staleness follow OKF v0.3 on randomised and boundary cases | verified here (consistency with an oracle by the same author) | E2 |
| Two executors with no shared code can run one contract with unchanged tools | verified on a proxy only (scripts, not agents) | E3 |
| A claim is exclusive when 8 processes race on one host | verified here, on Windows only (one host); Linux and macOS not yet run | E4 |
| A status field that disagrees with its folder is caught | verified here | E5 |
| `setup.sh` and `update.sh` work from a clean clone, are idempotent, and leave files you changed alone (a modified managed file gets the release version beside it as `.hive-new`) | tested locally on Windows (Git Bash, Python 3.9 and 3.14); Linux and macOS CI configured, first run pending | `scripts/test-setup.sh`, `scripts/test-update.sh`, `docs/verification-log.md` |
| The tools need only Python 3.9+ and its standard library; nothing is installed | verified here on Python 3.9.25 and 3.14.7 (Windows); other platforms pending CI | `docs/verification-log.md` |
| The validator detects a claim that is false but well-formed | **no**: it checks computability only | E3 control |
| A holder that crashed while working can be told from a live one | **no** | E4 |
| Any real agent harness can follow the protocol from the prompts | hypothesis | `prompts/` are unrun drafts |
| A new domain can be adopted in one evening | hypothesis | the playbook's estimate |
| The merge brief improves the quality of human review | hypothesis | `research/2026-12-11-human-oversight-comprehension-gap/` |
| The OKF fields keep a real knowledge base honest over weeks | hypothesis | open question Q1 |
| State as folder versus as a field: which scales better | not tested | open question Q3 |
| The lock works across machines or network file systems | not tested | open question Q2 |

The open questions and the evidence that would answer each are in
[`experiments/experiment-log.md`](experiments/experiment-log.md).

## Where this comes from

The pattern was applied by its author in private workspaces (author-reported, not verifiable, not evidence for this
repository). Nothing from those workspaces is published here: the templates, the validator and the lock were re-implemented
in English for this repository, the example is fictional and the experiments use synthetic data.

This repository was built by its author with an AI coding agent. Rely on the tests, the experiments and the recorded runs
in [`docs/verification-log.md`](docs/verification-log.md), not on the authorship. A separate review pass found defects
that were fixed before release (see [`CHANGELOG.md`](CHANGELOG.md)).

## What this repo is not

- **Not a harness.** It does not run models, call tools or schedule agents. It gives any harness that can read and
  write files and run commands a shared structure.
- **Not an orchestrator.** There is no central process; agents coordinate through files.
- **Not a platform or a product.** It is a set of conventions, templates and small scripts.
- **Not evidence that agents behave well.** The validator checks that claims are well-formed and citable, not that
  they are true. Experiment E3 shows a falsely successful run passing every check.
- **Not tested at scale.** One synthetic example, one host for the lock, no real multi-agent runs in this repository.
- **Not finished.** It is version 1.0.0 of a pattern with a written list of what is untested.

## Roadmap

Each item says which open question it would close.

- **v1.1, real harnesses (Q4):** run one contract on two real agent harnesses, publish the logs and an honest verdict;
  update the prompts from what actually happens.
- **v1.1, a second domain:** adopt the pattern on a different synthetic domain (for example alert triage) following only
  the playbook, and record what had to change.
- **v1.2, knowledge freshness in practice (Q1):** maintain a real knowledge bundle for weeks with a scheduled refresh contract.
- **Later, concurrency beyond one host (Q2):** multi-host runs with injected failures, then decide whether a stronger lock is worth its cost.
- **Later, human review (Q5):** a counterfactual line in each decision, approval-rate metrics and a fresh approver; measure whether review improves.
- **Later, housekeeping:** per-type completion-check scaffolding, a written script-review policy, a Windows CI job, and a
  possible rename of the close-out `verified` field to avoid confusion with OKF's `verified`.

## Rules of this repository

- English only. File names are lowercase ASCII kebab-case (a few conventional upper-case names are allowed). Dates are ISO 8601.
- Templates and synthetic examples only: no real data, no credentials, no private logs. `scripts/leak-sweep.sh` enforces it.
- `research/` notes are immutable once committed. A change is a new dated folder that says what it supersedes.
- A change to `pattern/` is a pattern decision: the commit message states the motivation.
- One experiment per entry in the log; no experiment without a written hypothesis; no verdict without a result file.
- Releases are git tags `vMAJOR.MINOR.PATCH` with a matching `VERSION` file and a dated entry in `CHANGELOG.md`.
  `scripts/update.sh` installs only tagged releases.
- Machine-written result files carry their date, environment and command in the header.

## License

MIT. Copyright (c) 2026 Kirill Galkin. See [`LICENSE`](LICENSE).
