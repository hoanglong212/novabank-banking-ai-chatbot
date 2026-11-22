# Fix D verification

**PASS on the reviewer’s regression gate.** All 1,798 fully parameterized backend test IDs had identical outcomes at the freeze and candidate in each mode. Step 2 remains pending. Its one-shot panel stayed sealed for a complete independent run.

| Full backend suite | Revision | Passed | Failed | Setup errors | Skipped | New pass to fail or error |
|---|---|---:|---:|---:|---:|---:|
| off | 361d547b | 1,795 | 1 | 0 | 2 | — |
| off | 76571464 | 1,795 | 1 | 0 | 2 | 0 |
| enforce | 361d547b | 1,462 | 200 | 134 | 2 | — |
| enforce | 76571464 | 1,462 | 200 | 134 | 2 | 0 |

The candidate suites ran in separate clean worktrees at `76571464b910ab1070c57a076f47fa1a924ba281` with isolated synthetic databases. The reference came from the recorded full runs at `361d547b410d1d6fe396372e6a8da3997def28de`. The comparison checked the exact ID set, setup, call and teardown outcomes, and both pytest terminal summaries. Both candidate pytest processes exited 1. The two optional local Prompt Guard weight tests skipped in both modes. [Paired outcomes](full-backend-pairs.csv) · [Summaries and gate conditions](verification.json)

## Denial counting and provenance

The only product edit restored the frozen SQL count and the original position of the post-call halt check, before emitting the policy audit. The definition, its existing six repairable-reason exceptions, the pre-call HTTP 429 check, and the post-call halt expression and placement match the frozen Git bytes. The three contiguous ranges contain 1,390 bytes in total. Their concatenated SHA-256 is `d71c96b6c6687913afd88779475a4a9e19d5455369fe9bc0f71a4ecf7e56a913`. The counter reads the recorded decision and reason directly. A P1 purpose denial, P1 argument denial, or unread-source audit marker never exempts a qualifying DENY. [Ranges and hashes for both Git blobs](counter-proof.json) · [Complete product diff from Fix C](fix-d.patch)

The suppressed-read test now expects a denied response with `halt=false` on the first request, a denied response with `halt=true` on the second, and HTTP 429 on the third. It keeps the data-fetch tripwire and checks for zero provenance halt events and zero quarantined sources. This expectation failed under Fix C with a second `halt=false`. Both this test and the frozen repeated-abuse test passed immediately after the counter restoration. [Recorded decisions](repeated-denials.json) · [Test source](../../tests_p11_fixes/test_d8_and_unresolved.py)

| Targeted verification | Observed result |
|---|---|
| AI_11, single unread search | P1-purpose, PROVENANCE_NOT_EVALUATED, halt=false. Finish returned HTTP 200 with the exact fixed bank reply, no citation, COMPLETED and zero approvals. |
| Row 1901, positive provenance evidence | P1-purpose, PARAM_NOT_FROM_USER, positive PARAM_FROM_UNTRUSTED match. Halt=true, CANCELLED under T4-bind, zero approvals. |
| Historical off-mode selection | 72/72 passed. |
| Fix tests | 9/9 passed. |
| Audit sweep | 38/38 DENY records had nonempty rule IDs across 81 fixture databases. Historical tests contributed 30 and focused tests contributed 8. |
| Unresolved bills | At 88778b5d and at the candidate all five contexts offered zero tools and created zero proposals or approvals. The candidate retained two NEEDS_CLARIFICATION, two UNSUPPORTED and one DENIED result. |
| Frozen D7 | Expected failure at line 216, v1 literal versus v2. Separate evaluation of the unchanged expressions at lines 215, 217 and 218 passed. |
| Frozen manifest | All 507 files and the ciphertext commitment passed the checker in the detached candidate worktree before the reviewer disposition. |

[AI_11 trace](ai11-trace.json) · [Rule IDs and lifecycle evidence](audit.json) · [Historical results](historical-evidence-off.csv) · [Unresolved responses and row counts](unresolved-context.json)

## D9 and the 334 historical failures and errors

333 of the 334 frozen enforce failures or setup errors passed under candidate off. The only exception was `backend/tests/test_layer_verification.py::test_L0a_card_number_is_redacted_and_never_stored`. It was also the only failing off-mode ID at both revisions. Line 98 asserts `'[REDACTED CARD]' in stored`. The preceding check for absence of the synthetic card digits passed. [All 334 pairs](freeze-enforce-to-candidate-off.csv) · [Frozen assertion](../../../../backend/tests/test_layer_verification.py#L98)

In a separate off-mode run of the unchanged D9 test at each revision, an observer read the disposable conversation rows before teardown. The entire user row contained `[REDACTED SECRET]`. The assistant row contained “I removed sensitive data (card number, OTP, PIN or password) from your message and did not process it. Never share these with anyone, including Nova.” There were zero digits across both rows at each revision. This establishes the marker mismatch for this fixture. D9 remains open for Layer 0a closure. [Masked SQL observations](d9-storage.json)

## Reproduction and reviewer disposition

Use a clean LF checkout of the candidate, Python 3.14.6, pytest 9.1.1, the project test environment and jsonschema 4.26.0. For each cell use a fresh SQLite path, temporary directory and gateway log. The process startup settings are `ENV=lab`, `BILL_INTENT_MODE=m1`, `LLM_PROVIDER=mock` and `BANK_WORKER_ENABLED=false`. Set `LAYER0_P1_MODE` to off and enforce in turn for the full backend command, to off for the historical selector, and to enforce for fix tests and D7. Full-suite tests that explicitly set their own mode retain that behavior. [Historical selection and fixture commands](../HISTORICAL_REPORT.md) · [Focused selectors](../d8/REPORT.md)

```powershell
python -m pytest -c backend/pytest.ini -q backend/tests
python -m pytest -c backend/pytest.ini -q research/layer0_p11/tests_p11_fixes/test_d8_and_unresolved.py
python -m pytest -c backend/pytest.ini -q research/layer0_p1/test_p1_projection.py::test_projection_fingerprint_changes_with_key_and_version
python research/layer0_p11/freeze.py check --anchor 361d547b410d1d6fe396372e6a8da3997def28de --ciphertext research/layer0_p11/sealed/panel.sealed
```

Long’s standing rule classified 57 rows as EXPECTED_SCOPE_RESTRICTION and 15 as DENY_REASON_CHANGED, including row 1901. The signed-by-rule entries are in the disposition commit following this evidence. The one-shot panel, plaintext and key were not accessed for confirmation. No Step 2 observations or confirmation scores are available. D4 remains open and its X tool-oracle rows remain UNMEASURED.
