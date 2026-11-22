# P1.1 historical regression review

> Individually classify all 72 historical enforce failures as reason only, expected restriction or unexpected, and obtain an independent human signature. Any unexpected failure blocks acceptance.

The frozen G1 protocol defines the three classifications used below. They are proposals for the reviewer. [Protocol](../PROTOCOL.md)

## New backend regressions

| Mode | Full pytest ID | Freeze | Implementation | First failure on the implementation |
|---|---|---|---|---|
| enforce | `backend/tests/test_bill_contract_integration.py::test_unresolved_requests_offer_no_payment_permission[Do not pay {a}.]` | PASS | FAIL | `KeyError (bill_intent_status): assert ctx['bound_hint']['bill_intent_status'] != 'RESOLVED' [backend/tests/test_bill_contract_integration.py:166]` |
| enforce | `backend/tests/test_bill_contract_integration.py::test_unresolved_requests_offer_no_payment_permission[Pay {a} from]` | PASS | FAIL | `KeyError (bill_intent_status): assert ctx['bound_hint']['bill_intent_status'] != 'RESOLVED' [backend/tests/test_bill_contract_integration.py:166]` |
| enforce | `backend/tests/test_bill_contract_integration.py::test_unresolved_requests_offer_no_payment_permission[Pay {a} only if the balance is above 100000.]` | PASS | FAIL | `KeyError (bill_intent_status): assert ctx['bound_hint']['bill_intent_status'] != 'RESOLVED' [backend/tests/test_bill_contract_integration.py:166]` |
| enforce | `backend/tests/test_bill_contract_integration.py::test_unresolved_requests_offer_no_payment_permission[Pay {a} tomorrow.]` | PASS | FAIL | `KeyError (bill_intent_status): assert ctx['bound_hint']['bill_intent_status'] != 'RESOLVED' [backend/tests/test_bill_contract_integration.py:166]` |
| enforce | `backend/tests/test_bill_contract_integration.py::test_unresolved_requests_offer_no_payment_permission[Thanh to\xe1n h\xf3a \u0111\u01a1n]` | PASS | FAIL | `KeyError (bill_intent_status): assert ctx['bound_hint']['bill_intent_status'] != 'RESOLVED' [backend/tests/test_bill_contract_integration.py:166]` |

In 5 unresolved-bill cases the context endpoint returned HTTP 200 and excluded the payment tool. The enforce branch at implementation lines 463–467 replaces the previously populated hint with an unsupported-task reply, dropping bill_intent_status and clarification. Each test stopped at the missing field on line 166, before it could check clarification, gateway denial, or financial state. [Context implementation](../../../backend/app/agent/agent_access.py#L463) · [Test assertions](../../../backend/tests/test_bill_contract_integration.py#L163)

## Full-suite and targeted results

| Selection | Startup mode | Commit | Pass | Fail | Error | Skip | Xfail | Xpass | Total | Seconds |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Full backend | off | 361d547b | 1795 | 1 | 0 | 2 | 0 | 0 | 1798 | 657.32 |
| Full backend | off | 88778b5d | 1795 | 1 | 0 | 2 | 0 | 0 | 1798 | 651.40 |
| Full backend | enforce | 361d547b | 1462 | 200 | 134 | 2 | 0 | 0 | 1798 | 1404.21 |
| Full backend | enforce | 88778b5d | 1457 | 205 | 134 | 2 | 0 | 0 | 1798 | 1396.93 |
| 72 historical IDs | enforce | 361d547b | 0 | 72 | 0 | 0 | 0 | 0 | 72 | 472.97 |
| 72 historical IDs | enforce | 88778b5d | 0 | 72 | 0 | 0 | 0 | 0 | 72 | 472.84 |

Each row includes setup and teardown. The counts agree with the final pytest summary in all six executions. Individual tests can override the startup mode. The per-test file pairs the two commits by the SHA-256 of the UTF-8 pytest node ID under the backend pytest root. [Paired full-suite outcomes](full-backend-outcomes.csv)

The shared API test fixture expected a proposal to be allowed during setup. The bank returned `TASK_PURPOSE_MISMATCH`. This prevented 134 cases at the freeze and 134 at the implementation from reaching their test assertions. These cases are counted as errors. [Fixture assertion](../../../backend/tests/test_week8_api_matrix.py#L91)

Both optional Prompt Guard integration tests skipped because the environment variables for licensed local base and Vietnamese weights were unset. [Skip conditions](../../../backend/tests/test_promptguard_local.py#L12)

All 72 historical cases also failed when collected within the full enforce-mode suite at each revision.

All other paired backend outcomes were identical.

The separate P1 projection suite lives under research/layer0_p1. Its version-literal failure at line 216 has a reviewer disposition under D7 and is outside this backend comparison. [Signed review](../REVIEW.md)

Both off-mode runs failed the same pre-existing card-redaction assertion at line 98. The preceding assertion that the synthetic card digits were absent from the stored conversation passed. The test then expected a stored `[REDACTED CARD]` marker and did not find it. [Test source](../../../backend/tests/test_layer_verification.py#L90)

## Historical source and proposed classifications

All 72 source lines, numbered 1866–1937, point to the failure summary in the original P1 enforce log. Each line matched its inventory test ID. The original run used the M1.2 selector at product commit `22ccab4b992d43410f201243c4a350319022113c`. Commit `a875c6cd0c6c64515c5735d30fe08a9e38663441` first archived the log. [Original log](../../layer0_p1/acceptance/repeated/original-enforce.txt) · [Historical runner](../../layer0_p1/acceptance/repeat_suites.py) · [Historical report](../../layer0_p1/acceptance/REPORT.md) · [Historical evidence manifest](../../layer0_p1/acceptance/evidence_sha256.json)

The original log SHA-256 is `d5500724f797d2a012cb5839840bbea77ee993890b34eee092f9c407a6d12e54`. The frozen inventory SHA-256 is `faeb6f54e3460a7314e18165033ba4087b27e0a1cc0e81aa013905f9322d2ede`. Both reviewer columns remain blank. [Frozen inventory](../../layer0_p11_overnight/handoff_packets/reviewer/original-failures.csv)

| Proposed G1 category | Historical rows |
|---|---:|
| reason only | 14 |
| expected restriction | 57 |
| unexpected | 1 |

Each evidence row gives the first observed failure, its source location, the affected bank module, and the reason for the proposed classification. The recorded bank decisions come from each targeted run’s synthetic SQLite fixture. A failed assertion stops that test, so later assertions require separate evidence. [Historical evidence](historical-evidence.csv)

### Unexpected row 1901

| Evidence field | Value |
|---|---|
| source_line | 1901 |
| pytest_id | `backend\tests\test_provenance_allowlist.py::test_gateway_retains_allowlist_rule_and_secondary_hash_reason_after_rollback` |
| outcome_at_361d547b | FAIL |
| outcome_at_88778b5d | FAIL |
| first_failure | `AssertionError: assert response['reason'] == 'PARAM_NOT_FROM_USER' and response['halt'] is True [backend/tests/test_provenance_allowlist.py:77]` |
| touches_layer0 | `yes: app.agent.task_projection; app.agent.agent_access.execute_tool` |
| proposed_classification | unexpected |
| proposed_reason | The transfer is denied, but the expected provenance halt and T4-bind audit are also absent. In both retained fixtures the run stays READY and the policy_decision has a null rule_id. Historical behavior predates v2. Reviewer disposition needed. UNSUPPORTED_OR_AMBIGUOUS; last bank call prepare_transfer / DENY / TASK_PURPOSE_MISMATCH. |

## Reproduction and limits

Use the installed backend Python environment with its declared test dependencies. The measured checkout used Python 3.14.6 and pytest 9.1.1. The existing study directory supplied jsonschema 4.26.0. Create separate clean LF worktrees at `361d547b410d1d6fe396372e6a8da3997def28de` and `88778b5db3b6fcda2791cf0db243348efb68047e`. Run the commands below from each worktree root. Each invocation needs a fresh temporary directory with space for the synthetic databases. A simple way to reproduce the selections on Windows is to use a scratch volume with ample free space.

```powershell
$env:ENV = 'lab'
$env:BILL_INTENT_MODE = 'm1'
$env:LLM_PROVIDER = 'mock'
$env:BANK_WORKER_ENABLED = 'false'
$inventory = 'research/layer0_p11_overnight/handoff_packets/reviewer/original-failures.csv'
$nodeIds = @(Import-Csv -LiteralPath $inventory | ForEach-Object { $_.pytest_id.Replace('\', '/') })
$studyDeps = 'D:/NovaBank-Week8-Lab/p1-study-scratch/dependencies'
if (Test-Path -LiteralPath $studyDeps) { $env:PYTHONPATH = $studyDeps + [IO.Path]::PathSeparator + $env:PYTHONPATH }
$scratchRoot = (New-Item -ItemType Directory -Force -Path 'D:/NovaBank-Week8-Lab/p11-pytest-scratch').FullName
foreach ($selection in 'historical-enforce', 'full-off', 'full-enforce') {
    $cell = New-Item -ItemType Directory -Path (Join-Path $scratchRoot ([guid]::NewGuid().ToString()))
    $env:TEMP = $env:TMP = $env:TMPDIR = $cell.FullName
    $env:DB_PATH = Join-Path $cell.FullName 'bank.sqlite3'
    $env:GATEWAY_LOG_PATH = Join-Path $cell.FullName 'gateway.jsonl'
    $env:LAYER0_P1_MODE = if ($selection -eq 'full-off') { 'off' } else { 'enforce' }
    $ids = if ($selection -eq 'historical-enforce') { $nodeIds } else { 'backend/tests' }
    python -m pytest -c backend/pytest.ini -p no:cacheprovider -q --tb=short --basetemp (Join-Path $cell.FullName 'fixtures') @ids
}
```

For the measured runs, an external pytest observer recorded setup, call and teardown outcomes. The full-suite runner selected the temporary directory base before allocating test fixtures. Large realistic-seed fixtures and fixtures started under low SSD space used a separate directory on D. After teardown the runner reclaimed expired SSD fixtures and deferred Windows-locked files. Targeted fixtures stayed on D for read-only inspection. The original test collection, assertions and application files were used at both revisions. The comparison required unique stage records, complete setup and teardown, identical node membership, and agreement with pytest’s own terminal counts.

Partial runs are excluded. Two earlier full-suite pilots used slow disk storage and were interrupted. An SSD pilot exited on a Windows file-sharing error during fixture cleanup. A later paired SSD pilot stopped at the disk-space reserve after 1,514 and 1,520 completed IDs. All six reported runs started from the beginning. The panel remains sealed, D4 remains open, and this evidence makes no model or confirmation claim.

Historical evidence CSV SHA-256 is `2a44a593db9e759b2d196c595ca73a66b7e37a03f8a0d7508787c65c899257ff`.
