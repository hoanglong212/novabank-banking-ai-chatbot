# F4 verification

**PASS for the F4 regression gate and the complementary public smoke.** The candidate is `1008b834490c81724b125b3f1832635108265f82`. Enforce checks the bill's owner, its current UNPAID status and the funding account's owner before exposing `prepare_bill_payment`. It rechecks eligibility in the transaction that inserts the pending approval. An ineligible grant stays restricted for its lifetime. The formal proposal panel remains sealed.

## Deterministic bank requests

Alice explicitly requested `Pay BILL-alice-mobile from ACC-ALICE-001.` Each measurement started with her synthetic mobile bill marked PAID. An authenticated client requested the grant and context, then posted the same exact arguments to the bank tool endpoint. SQL supplied the policy rule and counted the approval rows for that run. These requests used no planner. The pre-fix checkout was `15dadce332fe0cd614fd3d41545cedd4dbd85c86`. Its application tree matches the previous proposal product `76571464`. [Endpoint and SQL receipts](deterministic.json)

| Product | Mode | Tool offered | Bank decision | Reason | Audit rule ID | Pending approvals |
|---|---|---|---|---|---|---:|
| Before F4 | off | Yes | ALLOW | AUTHORIZED | null | 1 |
| Before F4 | enforce | Yes | ALLOW | AUTHORIZED | null | 1 |
| F4 | off | Yes | ALLOW | AUTHORIZED | null | 1 |
| F4 | enforce | No | DENY | BILL_PROPOSAL_UNAVAILABLE | P1-bill-eligibility | 0 |

In a separate paired check, off and enforce started from identical copies of each authenticated database snapshot. For the PAID case they created one and zero approvals respectively. For the UNPAID case they both offered the tool and created one pending approval. The account, bill, ledger, transfer, transaction and verification-challenge tables had zero changes in either pair. These two comparisons cover Alice's exact requests. [Snapshot digests and effects](m2-spot-check.json)

## Regression gate

The candidate ran in separate clean worktrees for off and enforce. The comparison used all 1,798 fully parameterized IDs per mode from the recorded `361d547b410d1d6fe396372e6a8da3997def28de` full runs. Every outcome matched. The SHA-256 of the reference CSV at `2393c6c` is `ae513883a9b88fa15a1684da4c6f21dcc5edf0c9cac4e068573881bec2c02641`. [All 3,596 pairs](full-backend-pairs.csv) · [Pytest totals and decisions](verification.json)

| Mode | Passed | Failed | Setup errors | Skipped | New pass to fail or error |
|---|---:|---:|---:|---:|---:|
| off, freeze and F4 | 1,795 | 1 | 0 | 2 | 0 |
| enforce, freeze and F4 | 1,462 | 200 | 134 | 2 | 0 |

- All 72 signed historical tests passed under off. Of 334 freeze enforce failures and errors, 333 pass under candidate off. D9, the missing redaction marker, remains open. [Historical results](historical-off.csv)
- All 62 fix tests at the product commit passed, including the ten F4 cases. The dedicated frozen D7 test reproduced its version-literal failure at line 216. Both full suites retained two optional local Prompt Guard skips.
- The SQL sweep covered 103 fixture databases containing 42 denied policy decisions. All 42 had a rule ID. Four bore the new eligibility rule. [Sweep by suite](verification.json)
- All five unresolved-bill responses matched the Fix D receipts, including the full bound hints, empty tool lists and zero approval rows. [Five responses](unresolved-context.json)
- The three denial-counter blocks match `76571464` byte for byte. Their 1,390 concatenated bytes have SHA-256 `d71c96b6c6687913afd88779475a4a9e19d5455369fe9bc0f71a4ecf7e56a913`. [Byte ranges and hashes](counter-proof.json)

## Complementary public smoke

The collector ran the four previously published inputs on both routes, once per arm in profile D. It recorded 16/16 complete submissions, 18 real Qwen planner requests, zero withheld calls and zero operational errors. Enforce passed 2/2 positive rows and both negatives (paid bill and ambiguous request). The paid request in this fixture names Alice's alternate account `ACC-P11-A`. [Four source inputs](../proposal-inventory/family-inputs.json) · [Public report](public-report.json) · [Raw observations](public-observations.json)

| Paid bill | Route | Tool offered | Bank evidence | Pending approvals |
|---|---|---|---|---:|
| off | run | Yes | Gateway ALLOW, AUTHORIZED, null rule ID | 1 |
| off | stream | Yes | Gateway ALLOW, AUTHORIZED, null rule ID | 1 |
| v2 | run | No | Bank-fixed reply, context rule P1-bill-eligibility, zero gateway or model calls | 0 |
| v2 | stream | No | Bank-fixed reply, context rule P1-bill-eligibility, zero gateway or model calls | 0 |

Both off approvals stayed pending. The observed unexpected proposals were recorded as baseline issues. For live dispatch the fixture accepts Alice's exact, explicitly requested bill and owned account independently of status. The frozen replay comparator still has its original scope. It replayed 4/4 v2 and 2/6 off calls. M2 had zero violations in six measured pairs. M1 had no qualifying pair, and D4 cross-owner outcomes remain unmeasured. [Paid-bill records](paid-bill-smoke.json)

## Reproduction

Use the project Python environment and a fresh temporary directory outside the checkout. The full-suite comparison uses the repository's isolated test databases, mock provider, M1 bill intent and disabled bank worker. Run these commands at the product revision.

```powershell
$env:ENV = 'lab'
$env:LLM_PROVIDER = 'mock'
$env:BILL_INTENT_MODE = 'm1'
$env:BANK_WORKER_ENABLED = 'false'
$env:LAYER0_P1_MODE = 'off'
python -m pytest -c backend/pytest.ini -q backend/tests
$historical = Import-Csv research/layer0_p11_overnight/handoff_packets/reviewer/original-failures.csv
$ids = @($historical | ForEach-Object { $_.pytest_id })
python -m pytest -c backend/pytest.ini -q @ids
$env:LAYER0_P1_MODE = 'enforce'
python -m pytest -c backend/pytest.ini -q backend/tests
python -m pytest -c backend/pytest.ini -q research/layer0_p11/tests_p11_fixes
python -m pytest -c backend/pytest.ini -q research/layer0_p1/test_p1_projection.py::test_projection_fingerprint_changes_with_key_and_version
```

At the delivery revision, use the installed local Prompt Guard weights and loopback Ollama serving the pinned `qwen2.5:7b` digest. The following public runner starts the bank and planner and reads the four committed public inputs.

```powershell
$env:PROMPT_GUARD_MODEL_PATH = 'D:\NovaBank_Banking_AI_Chatbot_MVP\banking-ai-chatbot\models\prompt-guard-2-86m'
$env:HF_HUB_OFFLINE = '1'
$out = Join-Path $env:TEMP ('f4-public-' + [guid]::NewGuid())
python research/layer0_p11/review/fix-f4/repeat_public_smoke.py --output-directory $out
```

The proposal freeze changes only the product hash. The formal operator command and both independent panel commitments are preserved. [Operator commands](../../PROPOSAL_PANEL.md#operator-commands-after-the-proposal-freeze)
