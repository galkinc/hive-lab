# E2 result: OKF v0.3 trust and staleness check

- date: 2026-12-11
- environment: Python 3.14.7 on Windows 11
- command: `python3 experiments/e2-okf-seam/run.py`
- evaluation instant: 2026-12-10T00:00:00Z; documents: 1000; seed: 2026
- run time: 3.5 s (scanning the 1000 documents with hive-check trust: 2.72 s)

## Agreement with the oracle

- documents with a malformed field (reported, never treated as fresh): 55
- documents the oracle expects to be stale: 307
- tier distribution (oracle): {'unverified': 480, 'machine-confirmed': 266, 'human-reviewed': 254}
- disagreements between hive-check and the oracle: 0

## Boundary cases (check them against SPEC.md)

| Case | SPEC section | tier | result |
| :-- | :-- | :-- | :-- |
| now equals stale_after (stale when now >= stale_after) | 5.5 | unverified | ok |
| one second before stale_after is fresh | 5.5 | unverified | ok |
| date-only quoted: start of that UTC day (stale at 00:00:00Z) | 5, 5.5 | unverified | ok |
| date-only YAML-native: the same | 5 | unverified | ok |
| date-only the next day is fresh | 5 | unverified | ok |
| malformed stale_after is never fresh | 5.5 | unverified | ok |
| empty stale_after equals absent | 5.5 | unverified | ok |
| verification at exactly generated.at is current | 5.3 | human-reviewed | ok |
| verification before generated.at is not current | 5.3 | unverified | ok |
| only non-human verifier gives machine-confirmed | 5.3 | machine-confirmed | ok |

