# E1 result: validator mutation run

- date: 2026-12-11
- environment: Python 3.14.7 on Windows 11
- command: `python3 experiments/e1-validator-mutations/run.py`
- run time: 4.5 s

## Valid corpus

15 of 15 valid contract variants accepted (false rejections: 0).

## Single-fault mutants

- evaluated: 792 (plus 11 identical to their base and 85 type-preserving replacements, skipped)
- rejected: 703
- accepted: 89, of which 89 are explained by design and 0 are unexplained
- rejection rate: 88.8 % of all evaluated mutants; 100.0 % of the mutants not explained by design

## Accepted mutants explained by design

| Field | Accepted | Why that is acceptable |
| :-- | --: | :-- |
| `input.items` | 35 | input and output are free-form mappings of domain paths; only tmp/ and private references are checked |
| `output.report` | 35 | input and output are free-form mappings of domain paths; only tmp/ and private references are checked |
| `proposal.expected_delta.misroutes` | 5 | an expected delta may be negative (a reduction) |
| `proposal.threshold` | 5 | a threshold may be any number |
| `proposal.budget.compute_hours` | 5 | only agent_hours and human_minutes are required ceilings |
| `closeout.dod.0.observed` | 2 | an observed value or delta may be a negative number |
| `closeout.dod.0.delta_vs_expected` | 2 | an observed value or delta may be a negative number |

## Unexplained accepted mutants (each one is a validator gap)

none

