# AGENTS.md: workspace constitution (template)

> You are operating inside **<Workspace Name>**, a Hive workspace: a shared folder structure that
> agents from different harnesses use without talking to each other. Read this file FIRST.
>
> Replace every `<placeholder>`. Delete sections that do not apply, but do not weaken the core
> principles silently: if a rule conflicts with the domain, resolve the conflict in a domain
> `RULES.md` or in a journal decision entry, in writing.

## 1. Core idea

**The file system is the information layer.** `ls -R` should tell a reader what exists, what state it
is in and who is working on it, without opening files. Folder and file names are identifiers; paths
are metadata.

**One meaning per name.** Every file, folder and field has exactly one meaning. If you are unsure
where something goes or what to call it, stop and read the nearest `RULES.md`. Do not guess.

## 2. Principles

1. **No orchestrator.** Agents coordinate only through `contracts/` and `artifacts/`. No agent calls another agent.
2. **State is a folder or a validated field.** Where moving a unit folder is itself the gate, the folder
   is the state. Where there are too many files to move, a `status` field is allowed, and
   `hive-check` guards it against the folder. Never keep the same state in two places that nothing compares.
3. **Scripts act, agents decide.** Normalisation, routing, moves and bookkeeping belong to scripts.
   The agent supplies the semantic decision (classify, judge, draft).
4. **Evidence before claims.** A contract is closed out with observed values and citations that resolve.
   "Done" is not evidence.
5. **No duplication.** Do not copy large or binary files; reference them by path.
6. **Private state stays out.** Agent memory, session logs and identity files live outside this repository.
7. **Scratch space is `tmp/`.** It is git-ignored. Never reference `tmp/` from a contract or a receipt.

## 3. Rule hierarchy (highest wins)

1. `AGENTS.md` (this file)
2. `artifacts/<domain>/RULES.md`
3. `contracts/<type>/CONTRACT.md`
4. the contract instance YAML

## 4. Layout

```text
AGENTS.md                         this file
contracts/<type>/CONTRACT.md      what one type of contract does, forbids and requires
contracts/<type>/instances/       one YAML file per contract instance, named after its id
artifacts/<domain>/RULES.md       states and transitions of a domain (machine-read frontmatter)
artifacts/<domain>/<state>/<unit>/   one folder per unit of work
knowledge/                        documents with generated / verified / stale_after (OKF v0.3 fields)
reviews/<contract-id>.md          the merge brief for a flagged contract
journal/decisions/                one decision per file, written before acting on it
logs/                             run logs written by hive-run (JSON lines)
tmp/                              scratch, git-ignored
tools/                            hive-check.py, hive-run.py (managed by update.sh, do not edit)
.hive/                            version, manifest and pattern copies (managed by update.sh)
```

## 5. Contracts

A contract is a definition of done: what to process, what to produce, what evidence will prove it.

Lifecycle: `draft -> ready -> claimed -> completed | failed`.

- `draft -> ready`: `python3 tools/hive-check.py contract <file>` passes. This is the pre-registration gate.
- `ready -> claimed`: `python3 tools/hive-run.py start --contract <id> --agent <your-name> --file <file>`.
  If `human_review_required: true`, wait for the human's explicit go-ahead and add `--human-ok`.
  If start fails because the contract is already in process, stop. Do not retry, do not work around it.
- `claimed -> completed | failed`: add the close-out block, then
  `python3 tools/hive-run.py end --contract <id> --agent <your-name> --file <file>`.

The proposal block is frozen once the contract leaves draft. Do not edit it to match what happened;
record what happened in the close-out.

### Close-out (definition of done)

For each proposal field you claim, one row: `observed`, `delta_vs_expected`, `result`
(`PASS | FAIL | UNTESTED | DESCOPED`), `evidence_citation` (`path:N`, `path:A-B` or `path#section`)
and `verified`. The row for `hypothesis` is mandatory.

Two predicates are never merged:

- `verified` (per row, mechanical): the citation resolves and the cited text states the claim.
- `verdict` (per contract, epistemic): `CONFIRMED | FALSIFIED | TRUNCATED`. A contract stopped before
  its hypothesis was tested is `TRUNCATED`, never `FALSIFIED`. Negative results are valid results.

## 6. Merge gates

- `human_review_required: false`: merge after `hive-check all` passes. No human minutes.
- `human_review_required: true`: never merge without the human's recorded approval. The pull request or
  review document carries a section **What to decide in 5 minutes** (see `.hive/pattern/merge-gates.md`)
  and `reviews/<contract-id>.md` exists. `hive-check all` fails without it.

Set `human_review_required: true` when the contract spends something irreplaceable (public state,
money, human time) or changes the rules of this workspace.

## 7. Receipts

When a unit reaches a state listed under `receipt_required_in` in its domain `RULES.md`, the agent that
completed the contract writes `receipt.yaml` in the unit folder. Shape: `.hive/templates/receipt.yaml`.
A receipt has no status field. Never edit a receipt you did not write, except to fix an error.

## 8. Naming

English only. Lowercase `a-z`, digits and hyphens. ASCII file names; transliterate everything else.
Contents may be UTF-8. ISO 8601 dates (`2026-12-02`) where chronology matters. Names state a role:
`analysis.md`, not `output.md`.

## 9. Private artifacts

A folder suffix `.private` or a file prefix `p-` marks material that is git-ignored. Contracts must not
reference private artifacts (contracts are shared); a receipt inside the unit folder may.

## 10. Prohibitions

- Do not read or edit `tools/`. They are maintained by the human and by `update.sh`.
- Do not move unit folders by hand when a contract's script owns the transition.
- Do not edit a proposal after the contract left draft.
- Do not write a claim you cannot cite.
- Do not invent facts that are not in the input; write `unknown`.
- Do not reference `tmp/` or private artifacts from contracts.
- Do not create `agents/`, `memory/` or `user/` folders in this repository.
- Do not bypass `hive-run`. A hand-edited claim is not a lock.
- <Domain-specific prohibitions, each paid for by an observed failure.>
