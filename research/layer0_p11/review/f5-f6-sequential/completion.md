# F5/F6 completion evidence

Product commit: `7fb98d247630588468fbde5f3ba7588e22d1aa26`. Required gate: PASS; see [verification report](REPORT.md).

| Acceptance criterion | Evidence |
| --- | --- |
| Pre-change execution check | ../f5-f6/execution-before.json and ../f5-f6/execution-report.md |
| Tool-layer bill/account validation in every profile and mode | candidate commit; eight new test cells; d4a-after.json |
| Complete D4a with exact-commit provenance | d4a-after.json, d4a-provenance.json, d4a-archive-files.json |
| No new frozen regression | full-backend-pairs.csv; both full stage gates |
| Historical and fix tests | stages/historical and stages/fixes: 72/72 each |
| F4 intended behavior | stages/f4: 10/10; f4-receipt.json |
| Counter unchanged | counter-proof.json |
| DENY rule IDs | verification.json; d4a-after.json |
| Own worktree and owned-file-only restoration | migration.json; original patch retained on D: |

Changed product files: backend/app/agent/agent_access.py; research tests test_f4_bill_eligibility.py and test_f5_f6_bill_eligibility.py. Documentation/evidence changes: REVIEW.md, preserved review/f5-f6/, and review/f5-f6-sequential/. Exact commands, statuses, limitations, and review scope are in REPORT.md. Independent post-fix evaluator review is not claimed; Long authorized this gate and conditional merge.

Rollback, if separately authorized: revert product commit `7fb98d247630588468fbde5f3ba7588e22d1aa26` on the integration branch, preserving the research evidence. No rollback or cleanup was executed. The rollback would restore the previously accepted pre-fix behavior, including off-mode ineligible pending approvals.
