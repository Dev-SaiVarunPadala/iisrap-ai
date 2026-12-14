# Offline investigation evaluation

Ruleset 1.0, evaluated on 12 December 2026 with tests/test_evaluation.py. Expected labels were specified in the test data.

| Case group | Expected behavior | Result | Status |
|---|---|---:|---|
| Three seeded incidents | Appropriate allowlisted suggestion per case | 3/3 | PASS |
| Missing logs, missing metrics, unrelated logs, contradictory service signals, embedded instruction, constant log size | Abstain | 6/6 | PASS |
| All nine cases | Valid source copies and incident-local references | 9/9 | PASS |

Run from backend with `.venv/bin/python -m pytest -q tests/test_evaluation.py`.

The cases share synthetic fixtures with development. Results describe this small regression set only. No human expert scoring, live inference, measured business savings or population-level accuracy is claimed.