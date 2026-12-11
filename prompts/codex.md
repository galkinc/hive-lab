# Run one Hive contract (Codex)

> Status: drafted for a Codex-style command-line agent. **Not yet run against the real harness.**
> The protocol is identical to `generic.md`; only the phrasing differs.

Start the agent with `WORKSPACE_ROOT` as its working directory and paste this file as the task, after replacing
the three values:

- `WORKSPACE_ROOT`: `<absolute path of the Hive workspace>`
- `CONTRACT_ID`: `<id of one contract with status: ready>`
- `AGENT_NAME`: `<a short stable name for you, for example codex-a>`

## Workspace

Work only inside `WORKSPACE_ROOT`. Many agent CLIs load `AGENTS.md` automatically; read it explicitly anyway,
because this task depends on it. Do not rely on any memory from earlier sessions: everything you need is in files.

## Read first, in this order

1. `AGENTS.md`
2. `contracts/<type>/CONTRACT.md` for the type of your contract
3. `contracts/<type>/instances/<CONTRACT_ID>.yaml`

Do not read `tools/`.

## Protocol

Run each command from `WORKSPACE_ROOT`. They write only inside the workspace, so they fit a workspace-write sandbox.

1. Claim:
   `python3 tools/hive-run.py start --contract <CONTRACT_ID> --agent <AGENT_NAME> --file contracts/<type>/instances/<CONTRACT_ID>.yaml`
   For `human_review_required: true`, do not claim until the person who started you says "go ahead" in this
   conversation; then add `--human-ok`.
2. Do the work. Scratch files go in `tmp/<CONTRACT_ID>/`.
3. Add the `closeout:` block to the contract file: a `verdict` and one `dod` row per claim, each with
   `observed`, `delta_vs_expected`, `result`, `evidence_citation`, `verified`. Open each cited place yourself
   before setting `verified: true`.
4. Check: `python3 tools/hive-check.py all .`
5. End:
   `python3 tools/hive-run.py end --contract <CONTRACT_ID> --agent <AGENT_NAME> --file contracts/<type>/instances/<CONTRACT_ID>.yaml`

## If a command refuses

Stop and report what the command printed. Do not remove lock files, do not edit the claim fields by hand, do
not rewrite the `proposal` block. If `hive-check` names a file you may change, fix it and run the check again.

## Limits

One contract only. Cite everything you claim. Write `unknown` instead of inventing a fact. Do not reference
`tmp/` or private artifacts from the contract. Do not move unit folders by hand when a script owns the move.

## Final message

Four lines: contract id, final status, close-out verdict, and the last line of the `hive-check all` output.
