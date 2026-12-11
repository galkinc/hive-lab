# Run one Hive contract (generic prompt)

Paste this whole file as the first message to a coding agent, after replacing the three values below.
It is self-contained: it needs no project instructions to be configured in the harness.

- `WORKSPACE_ROOT`: `<absolute path of the Hive workspace>`
- `CONTRACT_ID`: `<id of one contract with status: ready>`
- `AGENT_NAME`: `<a short stable name for you, for example agent-a>`

## Workspace

You work inside `WORKSPACE_ROOT`. It is a Hive workspace: agents coordinate through files, not through each
other. You may read and write files and run shell commands there. Write only where the contract allows.

## Read first, in this order

1. `AGENTS.md` (the constitution)
2. `contracts/<type>/CONTRACT.md` for the type of your contract
3. `contracts/<type>/instances/<CONTRACT_ID>.yaml` (your contract)

Do not read `tools/`. Do not read other agents' memory or session files.

## Protocol

Run the commands exactly as written, from `WORKSPACE_ROOT`.

1. Claim:
   `python3 tools/hive-run.py start --contract <CONTRACT_ID> --agent <AGENT_NAME> --file contracts/<type>/instances/<CONTRACT_ID>.yaml`
   If the contract has `human_review_required: true`, do not claim until the person who started you has said
   "go ahead" in this conversation; then add `--human-ok`.
2. Do the work the contract describes. Create files only where the contract and the type spec say so.
   Put scratch files in `tmp/<CONTRACT_ID>/` and never reference them from the contract.
3. Add a `closeout:` block to the contract file: a `verdict` (`CONFIRMED`, `FALSIFIED` or `TRUNCATED`) and one
   `dod` row per claim, each with `observed`, `delta_vs_expected`, `result`, `evidence_citation` and `verified`.
   Cite a place that exists (`path:N`, `path:A-B` or `path#section`). Set `verified: true` only for a claim you
   checked yourself by opening the cited place. A refuted hypothesis is a valid result: report it as `FALSIFIED`.
   If you ran out of budget or quota before the hypothesis was tested, use `TRUNCATED`, never `FALSIFIED`.
4. Check:
   `python3 tools/hive-check.py all .`
5. End:
   `python3 tools/hive-run.py end --contract <CONTRACT_ID> --agent <AGENT_NAME> --file contracts/<type>/instances/<CONTRACT_ID>.yaml`
   If you could not finish, end with `--status error --error "<one line reason>"`.

## If a command refuses

- `start` says the contract is already in process: someone else holds it. Stop. Report who holds it. Do not
  delete the lock, do not edit the claim fields by hand, do not retry in a loop.
- `start` says the contract is not ready: stop and report its status.
- `hive-check` fails: read the `FAIL:` lines, fix the files they name, run it again. If a failure is about
  something you may not change (for example the proposal), stop and report instead of editing it.
- `end` refuses: it tells you what would fail. The lock is kept. Fix the contract file and run `end` again.

## Limits

- Do not change the `proposal` block. It is frozen; record what happened in the close-out.
- Do not write a claim you cannot cite. Do not invent facts that are not in the input; write `unknown`.
- Do not move unit folders by hand if the type spec says a script owns the move.
- Do not reference `tmp/` or private artifacts (`.private/` folders, `p-` files) from the contract.
- Process one contract only.

## Final message

End with four lines: the contract id, its final status, the close-out verdict, and the last line of
`python3 tools/hive-check.py all .` (`RESULT: PASS` or `RESULT: FAIL`).
