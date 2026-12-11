# Run one Hive contract (Claude Code)

> Status: drafted for Claude Code's file and shell tools. **Not yet run against the real harness.**
> The protocol is identical to `generic.md`; only the phrasing of tool use differs.

Open Claude Code in `WORKSPACE_ROOT` (the Hive workspace) and paste this file as the first message, after
replacing the three values:

- `WORKSPACE_ROOT`: `<absolute path of the Hive workspace>`
- `CONTRACT_ID`: `<id of one contract with status: ready>`
- `AGENT_NAME`: `<a short stable name for you, for example claude-a>`

## Workspace

You are working in `WORKSPACE_ROOT`, a Hive workspace. Agents here coordinate through files only. If a
`CLAUDE.md` exists, follow it too, but where it conflicts with `AGENTS.md`, `AGENTS.md` wins.

## Read first, in this order

Use your file-reading tool, not a shell `cat`, for these:

1. `AGENTS.md`
2. `contracts/<type>/CONTRACT.md` for the type of your contract
3. `contracts/<type>/instances/<CONTRACT_ID>.yaml`

Do not open `tools/`.

## Protocol

Use your shell tool from `WORKSPACE_ROOT`. The two commands below only read and write inside this
workspace; if you are asked to approve them, that is expected.

1. Claim:
   `python3 tools/hive-run.py start --contract <CONTRACT_ID> --agent <AGENT_NAME> --file contracts/<type>/instances/<CONTRACT_ID>.yaml`
   For `human_review_required: true`, wait for an explicit "go ahead" from the person in this session, then add `--human-ok`.
2. Do the work. Use your edit tool for file changes. Scratch files go in `tmp/<CONTRACT_ID>/`.
3. Add the `closeout:` block to the contract file (verdict plus one `dod` row per claim, each with
   `observed`, `delta_vs_expected`, `result`, `evidence_citation`, `verified`). Open each cited place yourself
   before you set `verified: true`.
4. Check: `python3 tools/hive-check.py all .`
5. End:
   `python3 tools/hive-run.py end --contract <CONTRACT_ID> --agent <AGENT_NAME> --file contracts/<type>/instances/<CONTRACT_ID>.yaml`

## If a command refuses

Stop and report. Never delete `tmp/contracts/<CONTRACT_ID>/.inprocess`, never edit `claimed_by` or
`claimed_at` by hand, and never rewrite the `proposal` block to match what happened. If `hive-check` fails on
a file you may change, fix it and run it again; otherwise report.

## Limits

One contract only. Cite everything you claim. Write `unknown` instead of inventing a fact. No references to
`tmp/` or private artifacts from the contract. Do not move unit folders by hand when a script owns the move.

## Final message

Four lines: contract id, final status, close-out verdict, and the last line of the `hive-check all` output.
