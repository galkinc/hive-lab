# Adoption playbook: a new domain in one evening

> Goal: from an empty folder to one contract that an agent claims, executes and closes out, with the
> validator green. The time estimates below are targets for a first run, not measurements.

## Before you start

You need `sh`, `git` and Python 3.9 or newer. No packages are installed.

```sh
git clone https://github.com/galkinc/hive-lab.git
sh hive-lab/scripts/setup.sh my-workspace
cd my-workspace
python3 tools/hive-check.py selftest
```

`setup.sh` creates the layout, copies the validator and the templates, writes `.hive/manifest`, and prints
next steps. Run it again any time; it never overwrites files you changed.

## Steps (about three hours for the first domain)

1. **Name the lifecycle as folders (30 min).** Write the states of your domain as a path:
   `inbox -> accepted | rejected -> done`. You are done when you can explain the workflow to a stranger
   using only the tree. Copy `.hive/templates/domain-rules.md` to `artifacts/<domain>/RULES.md` and edit the
   frontmatter and the transition table.
2. **Fill the constitution (20 min).** Edit `AGENTS.md`: replace the placeholders, delete what does not
   apply. Do not weaken the core principles without writing the reason in `journal/decisions/`.
3. **Split every stage into decide and act (20 min).** For each stage write one sentence: "the agent decides X;
   a script does Y". If the sentence will not come, the stage is not ready.
4. **Write the script trio per stage (60 min).**
   - reader: extracts a bounded batch and prints previews only (cap lines and characters per item);
   - processor: consumes the agent's decisions file and does all normalisation and routing;
   - finalizer: moves folders, writes receipts, snapshots before bulk changes.
5. **Write the contract type (20 min).** Copy `.hive/pattern/contract-template.md` to
   `contracts/<type>/CONTRACT.md`. Seed Forbidden with the generic bans plus whatever you already know can
   go wrong. Set the batch size and the typical budget.
6. **Pre-register the first contract (15 min).** Copy `.hive/templates/contract-instance.yaml` to
   `contracts/<type>/instances/<id>.yaml`, replace every `replace-me`, and run
   `python3 tools/hive-check.py contract contracts/<type>/instances/<id>.yaml`. Fix what it names. When it
   passes, set `status: ready`.
7. **Run it with an agent (30 min).** Paste the prompt for your harness from `.hive/prompts/` (see
   `harness-neutrality.md`). The agent claims with `hive-run start`, works, adds the close-out and ends with
   `hive-run end`.
8. **Inspect by walking the tree (10 min).** `ls -R` plus the receipts plus `git log` should tell the whole
   story. If you need more than that to write a status report, the topology is wrong.
9. **Run the whole check.** `python3 tools/hive-check.py all .` must pass before you merge.

## Starting budgets (adjust once you have receipts)

- Batch: 10 items; 3 for stages that need heavy judgement.
- Preview: about 15 lines or 6000 characters per item.
- One batch per session, always. Resumability comes from the topology, not from a long context.

## The domain is "done enough" when

1. Two contracts run under the same constitution and differ only in content.
2. After an unattended run, the claims, receipts and diffs can be audited in under five minutes.
3. A different agent can be put into a stage with no change to the process (checked by actually doing it once).
4. A crash between any two steps loses only the in-flight batch, and it reruns cleanly.

Criterion 3 is the one this repository has not verified with real harnesses (see
`experiments/experiment-log.md`, E3 and the roadmap).

## Decisions to write down per domain

Do not skip these; each one is a rule someone will otherwise rediscover the hard way.

- **Completion validator.** Turn the completion criteria of each contract type into a command with an exit
  code (a `check` script beside the finalizer), so "done" is not an opinion.
- **Script review policy.** Who may read and change the scripts, and how a script change is reviewed.
- **Single writer.** Who claims, and what a stale lock means in your environment (`concurrency.md`).
- **Freshness.** For facts that expire, use `stale_after`; for machine-written documents, `generated` and
  `verified` (`topology.md`, section "Knowledge documents").
- **Who is the human gate.** Which contracts are flagged, and who writes and reads the brief.

## Updating later

`sh scripts/update.sh` in your workspace pulls the latest tagged release of the pattern, updates the files
the pattern manages (`tools/`, `.hive/`), leaves your files alone, and writes `<file>.hive-new` next to any
managed file you modified. `--dry-run` shows what would change.
