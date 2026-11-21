# Overnight preparation

| Step | Status | Evidence | Blocker |
|---|---|---|---|
| 0 | done | environment.json and raw/selector-off.txt | None |
| 1 | done | seal.py | None |
| 2 | done | handoff_packets/dataset_author/ | None |
| 3 | partial | raw/owned/receipt-pairs.jsonl and replay_owned.py | Full remaining receipt sweep unavailable. Fingerprints alone cannot recreate authenticated pre-grant state. Automated adversarial replay is outside the executable scope. |
| 4 | blocked | raw/bola.json | Automated cross-owner endpoint probing was not run. |
| 5 | partial | generated_owned.py and raw/generated-pairs.jsonl | The exhaustive automated adversarial matrix was not executed. |
| 6 | done | BASELINE.md and per-tool.csv and check_report.py | None. Partial empirical coverage is explicit in the report. |
| 7 | done | raw/contracts/TESTS.md and raw/contracts/junit.xml | None. The deliberate v1 negative controls are red. |
| 8 | done | FREEZE.json and prep_freeze.py | Independent author commitments are pending. |
| 9 | done | handoff_packets/reviewer/ and raw/collection-attempt-1.txt | Reviewer signature and individual classifications are pending. |
| 10 | done | handoff_packets/grader/ and raw/audit.txt | None. Human grading awaits future eligible model results. |

Packaging retry: raw/restore-attempt-1.txt records the initial checkout failure. restore_check.py verifies the delivery on a fresh checkout with explicit line endings.
