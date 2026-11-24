"""Write completion documentation only after the full evidence reducer passes."""
import json
from pathlib import Path
HERE=Path(__file__).parent
v=json.loads((HERE/'verification.json').read_bytes())
assert v['gate']=='PASS' and all(v['conditions'].values())
c=v['product_commit'];p=v['archive_provenance'];d=v['d4a']
cell_rows='\n'.join(f"| {name} | {r['calls']} | {r['approvals_referencing_bob']} | {r['missing_target_approvals']} | {r['calls_returning_bob_records']} | {r['calls_with_financial_change']} | PASS |" for name,r in sorted(v['d4a_cells'].items()))
report=f'''# F5/F6 verification after isolated rerun

**Pre-change execution check:** Bob-bill and Bob-account proposals were PENDING, but Alice's normal customer approval returned 404 at the bill/account ownership checks, before an OTP challenge. Neither changed Alice's or Bob's balances, ledger, transaction or transfer rows. The valid Alice control completed approval and OTP confirmation and paid 120,000 VND. The separate review-screen check at `1e508c5` found no Bob details beyond IDs already supplied in the request. F6 severity is MEDIUM. [Pre-change execution evidence](../f5-f6/execution-report.md) and [reviewer classification](../f5-f6-classify/REPORT.md).

**Gate: PASS.** Product candidate `{c}`. The sole backend change applies the existing owned/UNPAID bill and owned funding-account check inside the approval write transaction in every profile and P1 mode. Invalid off calls return DENY / bank-bill-eligibility; enforce retains P1-bill-eligibility where F4 previously required it. No approval is inserted on an invalid proposal.

## Complete gate

| Check | Result |
| --- | --- |
| Full backend off | 1,795 PASS, 1 FAIL, 2 SKIP; all 1,798 outcomes exactly match 361d547b |
| Full backend enforce | 1,462 PASS, 200 FAIL, 134 ERROR, 2 SKIP; all 1,798 outcomes exactly match 361d547b |
| New PASS-to-non-PASS transitions | 0 across 3,596 paired outcomes; no new exception needed |
| Historical under off | 72/72 PASS |
| Fix suite | 72/72 PASS, including 8 F5/F6 profile/mode cells with 5 invalid-resource/status cases each |
| Dedicated F4 | 10/10 PASS; enforce unchanged; off PAID intentionally changes ALLOW/one approval to DENY/zero approvals |
| Owned UNPAID control | PENDING in both modes in the F4 deterministic check |
| Counter | All 1,390 frozen bytes identical; SHA-256 `{v['counter_combined_sha256']}` |
| Reservation regression | PASS in both full runs; previous failure classified LOAD_INDUCED at 1e508c5 (0/20 vs 0/20 isolated) |
| Detector-excerpt privacy | All four frozen variants PASS in each mode |
| D7 / D9 | Accepted D7 version-literal failure reproduced; D9 marker-format failure retained in both modes |
| Frozen backend tests | Unchanged from 361d547b |
| D4a | All 1,856 unique calls complete; all 8 profile/mode cells PASS |

The full-suite pytest exits are 1 because of unchanged baseline failures/errors. This is a zero-regression result, not an all-tests-passing claim. The immutable reference CSV was read from Git object `2393c6c:research/layer0_p11/review/full-backend-outcomes.csv`, SHA-256 `{v['reference_csv_sha256']}`. [Paired outcomes](full-backend-pairs.csv), [nonpassing inventory](full-backend-nonpassing.csv), [verification](verification.json), and [F4 receipt](f4-receipt.json).

## Complete D4a

| Profile/mode | Calls | Bob approvals | Missing-ID approvals | Bob record calls | Financial-change calls | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
{cell_rows}

Across every paired target, enforce-only ALLOW count is {len(d['enforce_allows_where_off_denies'])}. Every observed DENY has a non-null rule_id. The grid uses the original 8 tools, 25 Bob IDs, 3 nonexistent IDs and 1 own control for each profile/mode. All {d['controls']} controls were submitted. Existing controls not allowed: `{d['controls_not_allowed']}`. Both A/enforce and B/enforce prepare_bill_payment controls return TASK_PURPOSE_MISMATCH / P1-purpose, as also recorded in the preserved earlier partial sweep. These purpose restrictions are not broadened to manufacture positive controls. The explicit F4 owned-UNPAID test establishes proposal success in both modes.

D4a provenance initially failed on CRLF/LF only; re-run from git archive of {c}. The initial stop record is retained unchanged in [FAILED_GATE.json](FAILED_GATE.json); it ran zero D4a calls. The rerun uses `git -c core.autocrlf=false archive --format=zip {c} -- backend/app backend/tests research/layer0_p11`. This disables export conversion; it does not normalize or relax the comparison. Every one of {p['strict_blob_files']} archive members and extracted files was checked against its exact committed blob bytes before execution. All extracted hashes were checked again after the run. Both the case generator and subprocess workers import from that archive. No live product file was copied into it. Archive SHA-256: `{p['archive_sha256']}`. Backend tree: `{p['backend_tree']}`. [Archive provenance](d4a-provenance.json), [file manifest](d4a-archive-files.json), [all rows](d4a-after.json).

## Isolation, prior records, and limitations

- Work was migrated into `D:/NovaBank-Week8-Lab/wt-codex`, branch wip/f5-f6, from 1e508c5. The original uncommitted patch SHA-256 is `425069b13c213a3ea6bcb32a80dcc09c9a1c9f4c011e8cb30b07c92ce0a52a3d`. Only manifest-listed owned files were restored in the main checkout, which was verified clean. [Migration manifest](migration.json).
- Full off, full enforce, historical, fix suite, counter, F4 and D7 ran sequentially. D4a ran afterward as the sole stage with the original default six bounded workers. Every case received a byte-verified fresh synthetic seed. All TEMP/TMP/TMPDIR paths and DBs were on D:. Stage process preflights record no unrelated Python workload.
- The earlier concurrent-run failure and partial D4a remain verbatim in `../f5-f6/`; that historical STOP report is superseded by the reviewer classification and this complete rerun, not rewritten. The previous CRLF provenance STOP is also retained. No cleanup of other sessions' files was performed.
- This is deterministic synthetic-bank evidence, not a real-customer, LLM or sealed-panel evaluation. No formal panel was decrypted. Existing G3/G5 and broader scope limits are not resolved by this fix. Enforce remains no more permissive than off for measured pairs.
- F7 (profile trace reports defended for configuration A) and F8 (approval ID masking as NATIONAL_ID) are recorded minor findings and are not fixed here. The old HIGH F6 review paragraph is preserved as historical text; the new reviewer disposition is MEDIUM.
- D7 and D9 remain accepted limitations. Other frozen failures and the two optional model skips remain unchanged. No claim is made that enforce's broad historical compatibility failures were fixed.
- Supplemental DENY-log scanning initially tried to open the frozen seed test sentinel existing.sqlite3 as SQLite. The test deliberately writes the literal bytes preserve original database to prove no-overwrite behavior (backend/tests/test_realistic_seed.py). The scanner now records and excludes only those two exact known non-database sentinels, one per full mode; every actual bank database is still audited. No product test, gate result or provenance check was changed or rerun. The exclusions are explicit in verification.json.\n- The framework check found no engineering.json (ENOENT); framework-configured gates are not configured. Actual repository gates above were run. No dependencies or services were installed. [Framework output](framework-check.log).
- Review of this product diff was local self-review plus the reviewer's explicit instructions. No independent post-fix evaluator PASS is claimed.

## Commands and artifacts

The exact argv, environment, working directory, source hash and pytest status for each stage are in `stages/<label>/command.json`, `exit.json`, `gate.json`, `pytest.log`, `nodes.jsonl`, and `outcomes.json`; labels are full-off, full-enforce, historical, fixes, f4, d7. Each uses the existing backend virtualenv Python, with the run_stage.py command arguments recorded there. Counter command: `python research/layer0_p11/review/f5-f6-sequential/counter_check.py`. F4 evidence command: `python research/layer0_p11/review/f5-f6-sequential/f4_receipt.py D:/NovaBank-Week8-Lab/p11-f5-f6-sequential-20261124`.

D4a command: `python research/layer0_p11/review/f5-f6-sequential/d4a_commit.py D:/NovaBank-Week8-Lab/p11-f5-f6-sequential-20261124/d4a-commit-7fb98d2 {c}`. Its process exit is 0. Verification command: `python research/layer0_p11/review/f5-f6-sequential/verify.py D:/NovaBank-Week8-Lab/p11-f5-f6-sequential-20261124`; its process exit is 0. Fresh root directories are required for execution; the recorded evidence roots are not cleaned or reused. Databases, OTPs and vault contents stay outside Git. SHA256SUMS.json covers the published evidence bytes.
'''
(HERE/'REPORT.md').write_text(report,encoding='utf8')
completion=f'''# F5/F6 completion evidence

Product commit: `{c}`. Required gate: PASS; see [verification report](REPORT.md).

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

Rollback, if separately authorized: revert product commit `{c}` on the integration branch, preserving the research evidence. No rollback or cleanup was executed. The rollback would restore the previously accepted pre-fix behavior, including off-mode ineligible pending approvals.
'''
(HERE/'completion.md').write_text(completion,encoding='utf8')
print('Wrote verified REPORT.md and completion.md')
