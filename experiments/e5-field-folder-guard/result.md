# E5 result: status field versus folder guard

- date: 2026-12-11
- environment: Python 3.14.7 on Windows 11
- command: `python3 experiments/e5-field-folder-guard/run.py`
- units: 240 (20 without a status field, 220 with one); seed: 2026; `hive-check topology` took 0.98 s

| Corruption | Units | Flagged by the guard |
| :-- | --: | --: |
| field-edited | 20 | 20 |
| moved-field-stale | 20 | 20 |
| copied-to-second-state | 20 | 20 |
| moved-by-hand-no-field | 10 | 0 |

- false alarms on the 170 untouched units: 0 
- corruptions the field can expose: 60 of 60 detected
- hand moves of field-less units flagged: 0 of 10 (by design: without a field or history, a hand move looks like a legitimate transition)

