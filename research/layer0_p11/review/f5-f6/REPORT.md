# F5/F6 verification: STOP / FAIL

Step 2 was completed before product changes at `c97ea838f9d2bf678a824d95313b27dbb065326d`. Both Bob-resource proposals reached PENDING, but Alice's customer approval returned404 at the bill/account ownership checks. Neither issued an OTP challenge; neither changed Alice's or Bob's ledger, balances, transactions or transfers. The valid control completed approval and OTP confirmation with200 and paid120,000VND from Alice's account. [Execution evidence](execution-report.md)

The frozen enforce test `tests/test_document_review.py::test_concurrent_document_reservations_never_exceed_owner_limit` changed from PASS at361d547b to FAIL. SQLite `BEGIN IMMEDIATE` raised `database is locked`; the bank returned HTTP503, while the test requires409. This is outside the allowed D7/D9 exceptions. The gate stopped. Its cause is unclassified; no retry or unrelated fix was attempted. [Failure record](FAILED_GATE.json) · [Enforce log](full-enforce-partial.log)

| Check | Observed result |
| --- | --- |
| All fix tests | 72/72 PASS, including eight profile/mode cells with five invalid bill/account cases each |
| Historical off | 72/72 PASS |
| F4 enforce | No payment tool, DENY P1-bill-eligibility, zero approvals for PAID |
| F4 off | Intended change: DENY bank-bill-eligibility, zero approvals for PAID |
| Owned UNPAID control | Proposed in both modes |
| Counter | Byte-identical directly against361d547b; combined SHA-256 `d71c96b6c6687913afd88779475a4a9e19d5455369fe9bc0f71a4ecf7e56a913` |
| Fix-suite DENY rules | 53/53 present |
| Detector-excerpt privacy regression | All four variants PASS in each mode |
| D7 | Accepted version-literal failure retained |
| Full frozen comparisons | INCOMPLETE; one new enforce failure observed |
| D4a | INCOMPLETE: 1520/1856 calls; A/B/C complete, D partial |

Every completed D4a row had no Bob records returned, no Bob-resource or missing-resource approvals, and no financial changes; completed pairs had no enforce-only ALLOW. Partial results do not establish the requested all-cell gate. [Partial D4a rows](d4a-partial.jsonl)

The candidate changes only `backend/app/agent/agent_access.py` in product code: eligibility is checked in the approval-insertion transaction independently of profile/P1 mode, with the existing enforce reason preserved. The nonfrozen F4 test's off expectation was updated exactly as the reviewer authorized; eight new F5/F6 test cells were added. Frozen backend tests remain unchanged. The G4/F6 reviewer record was appended verbatim and its original prefix preserved.

No new commit was created. `F5/F6 fixed at <commit>` was not appended. Product, tests, reviewer append and evidence remain uncommitted for the reviewer's next decision. The already accepted REPORT_LAYER0.md and abandoned D9 record were not changed.

All runs used fresh synthetic databases, mock provider and disabled bank workers. Original D4a cases/workers were reused, extended to profilesB/C, with candidate backend hashes pinned. The wrapper's missing-approval summary field was corrected during execution; the stopped-run record independently counts the actual `approvals_created` rows. Sealed model panels were not opened. This is local self-review, not an independent post-fix evaluator approval.
