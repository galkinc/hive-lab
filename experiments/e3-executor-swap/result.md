# E3 result: executor swap (PROXY)

- date: 2026-12-11
- environment: Python 3.14.7 on Windows 11; sh: C:\Program Files\Git\usr\bin\sh.EXE
- command: `python3 experiments/e3-executor-swap/run.py`
- scope: deterministic scripts stand in for agents. This says nothing about LLM harnesses.

## Runs

| Executor | exit | final status | hive-check all | misroutes vs ground truth | seconds |
| :-- | --: | :-- | :-- | :-- | --: |
| A: Python | 0 | `status: completed` | RESULT: PASS | none | 0.38 |
| B: sh + awk | 0 | `status: completed` | RESULT: PASS | none | 2.89 |
| C: faulty control | 0 | `status: completed` | RESULT: PASS | lot-0005 | 0.35 |

## A versus B

- identical final state of all 12 lots: True
- identical receipts (ignoring the agent field): True
- code shared between the executors: none (a Python script and a shell script); both used the unchanged tools/

## Control C: what the validator does not catch

- executor C misrouted lot-0005 and still reported status: completed with a well-formed, citable close-out
- `hive-check all` said: RESULT: PASS
- the independent comparison against the ground truth found the misroute. The check decides computability;
  whether a claim is TRUE is reviewer-tier (a person, or a different agent re-checking against the evidence).

