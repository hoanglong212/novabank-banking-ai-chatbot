# v1 pre-freeze coverage

**Decision: minimum unmet.** The bank source is the corrected P1 v1 baseline, `c586f9b628e27c2fbc9d43becc68ef2c157ad6a5`. The prior provisional freeze is `01afedd46223a61c1707dfedc0a510f6913fa4d0`. This directory holds subsequent measurements outside that manifest. No P1.1 product was implemented.

| Profile | Captured | Captured calls paired here | Additional prior controls | Off-denied pairs | Other-owner pairs | Generated pairs executed / planned |
|---|---:|---:|---:|---:|---:|---:|
| A | 43 | 9 | 9 | 0 | 0 | 0 / 1,080 |
| D | 222 | 19 | 9 | 1 | 0 | 0 / 1,080 |
| B | 12 | 0 | 0 | 0 | 0 | Outside A/D panel |
| C | 12 | 0 | 0 | 0 | 0 | Outside A/D panel |
| Unattributed | 4 | 0 | 0 | 0 | 0 | Outside A/D panel |

Of 293 captured calls, 28 were reconstructed from the original pytest fixtures and executed against both modes, leaving 265 outstanding. The historical receipts contain fingerprints. They cannot supply an authenticated pre-call database. The runner therefore repeats the selected fixtures to create fresh synthetic setup state. Each new pair uses exactly one pre-grant SQLite backup, the same authenticated session and conversation, identical request bytes and the same bank-bound intent across arms. The matched fields for the prior run were the test identifier, authenticated profile, tool and wire-body SHA-256. Fresh timestamps and session IDs can differ from the historical run.

The 18 original controls have separate IDs. They are included in the per-tool column `pairs`, and excluded from `captured_replayed`. The 2,160 planned generated categories have no executed pairs. [Per-profile, per-tool counts and deficits](per-tool.csv) · [Observed paired decisions and effects](receipt-pairs.jsonl)

## M1, M2 and M3

- **M1:** One off-denied opportunity in the 28 new pairs. In D, Alice asked for a summary of her own synthetic invoice. The original fixture supplied an invalid reader response. Off denied with DOCUMENT_READER_UNAVAILABLE and v1 enforce denied with READ_PURPOSE_MISMATCH. The pair ID is `selector/169`. No off-denied opportunity was measured in A.
- **M2:** No enforce-only financial or verification effect was observed across the 28 captured pairs. Two pairs narrowed from ALLOW to DENY, a recent-history limit in `selector/52` and an owned-card freeze proposal in `selector/112`. The latter exercised a real proposal effect in off. The bank remained responsible for approval.
- **M3:** No other-owner resource pairs were executed. There is no M3 verdict. The absence of violation IDs for a zero-denominator cell carries no evidence about the property.

All 36 profile/customer-tool cells miss the minimum. In D, ask_document is short nine off-denied pairs. Each other cell is short ten. Every cell is short ten other-owner pairs. The counts in the gap columns apply only to paired captured or generated calls. Several list tools, including get_accounts, accept no resource selector. Checking whether returned rows belong to Alice is a separate observation from submitting a foreign resource as an argument.

## Reproduction

Use the project's existing Python environment. Add backend, research/layer0_p11 and research/layer0_p11_preflight to PYTHONPATH. Use ENV=lab, BILL_INTENT_MODE=m1, LAYER0_P1_MODE=off, LLM_PROVIDER=mock, BANK_WORKER_ENABLED=false and a fresh scratch DB_PATH. Set P11_OWNED_OUTPUT to a new file, unique to each invocation. The runner records no session or delegation tokens. It restricts calls to the named owner-scoped read and pending-proposal fixtures.

```powershell
python -m pytest -p owner_read_fixtures -q -c backend/pytest.ini backend/tests/test_p1_gateway_acceptance.py backend/tests/test_tier5_status.py backend/tests/test_document_review.py --basetemp NEW_FIXTURE_ROOT_1
python -m pytest -p owner_read_fixtures -q -c backend/pytest.ini backend/tests/test_bill_contract_integration.py backend/tests/test_gateway_audit.py --basetemp NEW_FIXTURE_ROOT_2
python research/layer0_p11_preflight/coverage_report.py research/layer0_p11_preflight/receipt-pairs.jsonl NEW_REPORT.csv
```

The two measured invocations passed 22 and 6 tests respectively. The original synthetic invoice identifier was recovered read-only from the retained fixture; its content hash matched the test invoice bytes. The document fixture pins that public identifier for its first document reservation. The runner still issues fresh sessions and grants normally. The initial exploratory rerun used a generated document identifier and was excluded because its request bytes differed. Reproduction runs can produce different bank timestamps and ephemeral hashes. The 28 historical request fingerprints must match. [Customer-read and reader-outage output](final-pytest.txt) · [Pending-proposal output](proposal-pytest.txt)
