# E4 result: double claim on one host

- date: 2026-12-11
- environment: Python 3.14.7 on Windows 11; 12 logical CPUs
- command: `python3 experiments/e4-double-claim/run.py 100`
- run time: 62.3 s

## Simultaneous claims

- rounds: 100; contenders per round: 8 (released together from a barrier); claim attempts: 800
- winners per round (number of rounds): {1: 100}
- rounds where the log, the contract file and the winner all agree on exactly one holder: 100 of 100
- why the 7 losers were refused in the with --file rounds: {'status check': 131, 'lock held': 569}
  (a loser that reads the file after the winner updated it is stopped by the status check; the rest by the lock)

- lock-only rounds (no --file, so the lock is the only arbiter): 100 rounds, 800 attempts
- winners per round (number of rounds): {1: 100}
- refusal reasons: {'lock held': 700}
- `hive-check claims` after all rounds: RESULT: PASS

## Failure cases

| Case | `hive-check claims` | Detected? |
| :-- | :-- | :-- |
| crash after the lock, before the claim is recorded (simulated by creating the marker) | exit 1, stale lock reported | yes |
| holder died while working (claimed, lock, log present) | exit 0 | no: indistinguishable from a live holder |
| a second claim on that contract is refused | exit 1 | yes |
| claim made by editing the YAML by hand (no lock) | exit 0, note printed | not prevented; noted only |

