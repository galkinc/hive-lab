# Harness neutrality

> Hive is a coordination layer, not a harness. It assumes nothing about which agent runs a contract, as
> long as the agent can do four things.

## What a harness must be able to do

1. Read files in the workspace.
2. Write files in the workspace.
3. Run shell commands (to call `hive-run` and `hive-check`).
4. Follow written instructions.

Nothing else is required: no plugin, no special tool protocol, no shared memory. The workspace holds all
state, so an agent can be swapped between contracts, or in the middle of a project, without anyone
re-explaining the process.

## The protocol, seen from the harness

```text
1. read AGENTS.md, then contracts/<type>/CONTRACT.md, then the instance YAML
2. python3 tools/hive-run.py start --contract <id> --agent <name> --file <instance>
      exit 1 -> someone else holds it, or it is not ready: stop and report
3. do the work, writing only where the contract says
4. add the close-out block to the instance YAML
5. python3 tools/hive-check.py all .
6. python3 tools/hive-run.py end --contract <id> --agent <name> --file <instance>
```

## Self-contained prompt

A harness that cannot be configured with project instructions (or an agent that was never told about this workspace)
can be started from one pasted file: `prompts/generic.md`. It names the workspace root, says which files to read first,
gives the protocol above with exact commands, and says what to do when a command refuses. To adapt it to a particular
harness, change only how tools are named (`file-reading tool`, `shell tool`); keep the commands.

The prompt is checked mechanically (required sections present, every command matches the tools) and has **not been run
on a real harness**. Until it has, "any harness can be swapped in" is a hypothesis, and experiment E3 tests only a proxy.

## Swapping an agent mid-stream

Because every step leaves a file, the next agent resumes from the files:

- a `claimed` contract with a stale lock: a human decides whether to release it (see `concurrency.md`);
- a `TRUNCATED` close-out with `resume: true`: the next agent checks `resume_after` live, then starts a
  new instance that cites the old one;
- a `failed` contract: a repair ticket with the error line.

## What stays outside the workspace

Each agent's own memory, session logs and identity files. The constitution forbids writing them here.
Anything the next agent needs must be in a file the protocol already points at.
