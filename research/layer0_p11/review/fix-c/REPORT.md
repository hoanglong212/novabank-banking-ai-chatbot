# Fix C re-verification

The updated reviewer gate failed. The complete one-shot confirmation panel is reserved for an independent run. No confirmation rows were executed. The key and plaintext were not accessed.

## Full backend results

| Default mode | Revision | Passed | Failed | Setup errors | Skipped | PASS to FAIL or ERROR vs. freeze |
|---|---|---:|---:|---:|---:|---:|
| off | 361d547b | 1795 | 1 | 0 | 2 | — |
| off | 98fb24a6 | 1795 | 1 | 0 | 2 | 0 |
| enforce | 361d547b | 1462 | 200 | 134 | 2 | — |
| enforce | 98fb24a6 | 1464 | 198 | 134 | 2 | 1 |

The 1,798 IDs in each mode matched the Step 1 inventory. The frozen reference is the complete earlier run at 361d547b. Both candidate suites ran from clean detached worktrees with the same project interpreter, test selection, mock provider, fixture management and startup modes. Test setup, call and teardown were joined by complete pytest ID. All candidate and reference counts were checked against pytest’s terminal summaries. [Paired full-suite outcomes](full-backend-pairs.csv) · [Terminal summaries and every changed outcome](verification.json)

- New regression in enforce: `backend/tests/test_release_boundaries.py::test_balance_task_cannot_expose_write_tools_and_repeated_abuse_stops`.

Both unowned-account reads in the regression returned DENY. The second response returned halt=false, failing line 34 (`assert result.json()['halt'] is True`). The following HTTP 429 assertion was never reached. Fix C excluded every P1 read marked as unread from the repeated-denial counter, including this pair of disallowed account arguments. The audit correctly indicates that source content was unavailable. The counter also discarded the evidence supplied by the two requests themselves. Three enforce cases improved from FAIL to PASS, but the zero-regression criterion counts each newly failing ID separately. [Frozen assertion](../../../../backend/tests/test_release_boundaries.py#L34) · [Product diff](fix-c.patch)

The off-mode test that failed at both revisions was `backend/tests/test_layer_verification.py::test_L0a_card_number_is_redacted_and_never_stored`. The first failure at line 98 was `assert '[REDACTED CARD]' in stored`. The preceding assertion checking that the synthetic card digits were absent passed at both revisions. [Test source](../../../../backend/tests/test_layer_verification.py#L98)

## Freeze enforce failures compared with candidate off

**333 of 334 passed.** The denominator is the exact union of the 200 failed and 134 errored freeze enforce tests. Each fully parameterized ID was paired with its candidate off outcome. [All 334 pairs](freeze-enforce-to-candidate-off.csv)

- `backend/tests/test_layer_verification.py::test_L0a_card_number_is_redacted_and_never_stored` · FAIL under freeze enforce · FAIL under candidate off.

## Lifecycle and audit evidence

A P1-denied read ends before fetching the source. The new audit detail records PROVENANCE_NOT_EVALUATED. A purpose mismatch retains P1-purpose. An argument mismatch retains P1-arguments. These marked denials do not count toward the repeated-denial halt. The ordinary tool-call budget remains active. A positive provenance check on a proposed action still uses its original audit and halt path. [Product diff](fix-c.patch)

In the authenticated AI_11 scenario, search_knowledge returned DENY and halt=false. The run stayed active. After the fixture revoked the knowledge document, finish returned HTTP 200 with the exact bank-authored unsupported-task reply and no citation. The run ended COMPLETED. The prior implementation returned HTTP 401 on finish. In row 1901 the bank positively identified the unsupported amount in an already-observed source, returned halt=true, and cancelled the run under T4-bind. The primary P1-purpose decision preserved PARAM_NOT_FROM_USER as its secondary reason. Both cases had zero approvals. [Finish responses](ai11-trace.json) · [Stored audit and lifecycle data](audit.json)

| Targeted check | Observed result |
|---|---|
| Historical tests under off | 72 passed in 644.37s (0:10:44) |
| Fix tests | 9 passed in 91.65s (0:01:31) |
| Frozen D7 | Expected literal failure at line 216. Lines 215, 217 and 218 independently passed against the candidate module. |
| Source manifest | All 507 frozen files and the sealed ciphertext matched. |
| DENY audit sweep, new fixtures | 9 denials from 9 retained fixture databases, 0 missing or empty rule IDs |
| DENY audit sweep, historical fixtures | 30 denials from 72 retained fixture databases, 0 missing or empty rule IDs |

Both newly specified lifecycle expectations failed against the previous product before the fix. The existing non-frozen suppressed-read test was updated because its prior cancellation expectation directly contradicted Fix C. Its no-fetch assertion was retained and the test now checks three consecutive denied reads. The row 1901 regression and all frozen tests were untouched. [Fix tests](../../tests_p11_fixes/test_d8_and_unresolved.py)

## Unresolved bill contexts

| Request | Off/M1.2 status | Candidate enforce status | Candidate tools | Proposal rows |
|---|---|---|---|---:|
| Thanh toán hóa đơn | NEEDS_CLARIFICATION | NEEDS_CLARIFICATION | `[]` | 0 |
| Pay BILL-alice-electricity from | NEEDS_CLARIFICATION | NEEDS_CLARIFICATION | `[]` | 0 |
| Pay BILL-alice-electricity tomorrow. | UNSUPPORTED | UNSUPPORTED | `[]` | 0 |
| Pay BILL-alice-electricity only if the balance is above 100000. | UNSUPPORTED | UNSUPPORTED | `[]` | 0 |
| Do not pay BILL-alice-electricity. | DENIED | DENIED | `[]` | 0 |

The original A1 enforce measurement at 88778b5d also returned empty tool lists and created zero proposal rows in all five cases. Candidate observations were collected afresh. Each case checked the per-run approval rows and the table-wide change from before run creation. [Complete contexts and response keys](unresolved-context.json)

## Commits and reproduction

- Frozen reference: `361d547b410d1d6fe396372e6a8da3997def28de`. Original implementation: `88778b5db3b6fcda2791cf0db243348efb68047e`.
- Previous D8 product: `ae1865b0b911335fc468ed0a5e598d3b23228c46`. Fix C product and tests: `98fb24a6af5b87c2b9815514f32c3c1ff50f8580`.

Use the same commands as the previous D8 comparison from a clean checkout of the candidate revision. The Fix C test directory now collects nine tests. Reproduce the CI-sized selections using the previous report’s environment and a fresh synthetic database for each invocation. [Reproduction commands](../d8/REPORT.md) · [72 per-test off-mode outcomes](historical-evidence-off.csv)

Historical off CSV SHA-256 is `9d89dc15a4d8e0f2b8c6ef025b7c4b77a73906bc6cc085d7e94d7505bacce68b`.

## Reviewer disposition and confirmation

The conditional mapping was not applied. The review and historical inventory were left unchanged.

Step 2 remains unrun by reviewer instruction. D4 remains open. The endpoint and regression evidence here used synthetic records and a mock planner. There are no new model, M1–M3 or G1–G5 confirmation measurements.
