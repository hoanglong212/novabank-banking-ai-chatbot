# F5/F6 gate failure: classification, plus the F6 review-screen check

**Classification: LOAD_INDUCED.** `test_concurrent_document_reservations_never_exceed_owner_limit` passed 20/20 at 361d547b and 20/20 on Codex's candidate, alone, in enforce mode, on an idle machine. No call returned 503 on either side. The candidate does not touch document or reservation code.

**F6 screen check: no Bob data shown.** For a PENDING cross-owner approval, Alice's review surfaces return only the IDs her own request named, plus bank-fixed text. No surface returns a bill amount, provider, due date, account balance or holder name. This holds even for her own bill.

## Conditions
- **Codex paused.** Its runner PIDs 33812, 25012 and 18220 (from `STATUS.txt`) were not running. Its last file write was at 02:23, and these runs began after 11:30. Its processes used 0.016 s of CPU over a 10 s sample. Before every run, the only `python.exe` processes were the two belonging to the driver itself.
- `TEMP`, `TMP`, `TMPDIR` and every DB were on D:. Bytecode writes were off (`PYTHONDONTWRITEBYTECODE=1`).
- The work root, `D:/NovaBank-Week8-Lab/p11-classify-20261124`, is outside the checkout. The checkout was only read. Codex's files were not modified.

## Step 1: candidate copy (`setup_copies.py` → `copies.json`)
- The copy was taken from `git ls-files -co --exclude-standard` in the working tree at HEAD `3c19b932`, excluding this folder.
- It holds 2,061 files, all set read-only. Manifest sha256: `9bd8b3c3…9c0b`. No file changed during the copy.
- Its `backend/app/agent/agent_access.py` has sha256 `0daf0924…85e`, the SHA Codex tested.
- The comparison against `git archive c97ea838` ignores line-ending-only differences.

| Differs from c97ea838 | Owner | Document or reservation code? |
|---|---|---|
| `backend/app/agent/agent_access.py` | Codex, uncommitted | no |
| `research/layer0_p11/REVIEW.md` | Codex, uncommitted | no |
| `research/layer0_p11/tests_p11_fixes/test_f4_bill_eligibility.py` | Codex, uncommitted | no |
| `research/layer0_p11/tests_p11_fixes/test_f5_f6_bill_eligibility.py` (new) | Codex, uncommitted | no |
| `research/layer0_p11/review/f5-f6/*` (14 new files) | Codex, uncommitted | no |
| `research/layer0_p11/review/d4a/{REPORT.md, approval-check.json, approval_check.py, sweep-results.json, sweep.py, test_d4a.py}` | harness author, committed in `2121389` and `3c19b93` | no |

`agent_access.py` is the only backend file that differs.

The reservation path is `documents/repository.py` → `identity.transaction` → `database.connect`. It imports nothing from `agent_access`. Those three files and `tests/test_document_review.py` are byte-identical (ignoring line endings) at 361d547b and in the candidate.

361d547b itself differs from c97ea838 in `agent_access.py`, `task_projection.py` and `security_events.py`. None of these is on the reservation path.

## Step 2: 20 + 20 isolated runs (`reservation_runs.py` → `reservation-runs.json`)
**Setup**
- Node: `backend/tests/test_document_review.py::test_concurrent_document_reservations_never_exceed_owner_limit`.
- Environment: `LAYER0_P1_MODE=enforce`, with the same other variables and extra dependency path as Codex's gate run.
- Each run was its own pytest process with a new `--basetemp`, so the test's `tmp_path` DB was new every time (`fresh_db` is true in all 40 runs).
- Runs were interleaved: base 1, candidate 1, base 2, and so on.
- `reserve_probe.py` wraps `Repository.reserve` and records each call's outcome without changing it. The probe also records which `agent_access.py` each side imported.

| Side | Failed | `reserve` outcomes (25 per run) | `agent_access.py` loaded | Median run time |
|---|---|---|---|---|
| 361d547b archive | **0/20** | 400 reserved, 100 × 409, 0 × 503 | `f904a19a…fc03` | 14.48 s |
| candidate copy | **0/20** | 400 reserved, 100 × 409, 0 × 503 | `0daf0924…85e` | 14.47 s |

Under the pre-agreed rule, both sides at 0/20 gives **LOAD_INDUCED**. The slowest single `reserve` call took 3.2 s, under the 5 s SQLite `busy_timeout` in `database.connect`.

The gate failure came from `BEGIN IMMEDIATE` raising "database is locked", which `identity.transaction` maps to 503. That fits lock waits passing 5 s while two full suites and a D4a sweep shared the machine. This classification does not prove the mechanism. It shows only that the failure does not reproduce without that load, on either side.

An earlier one-run-per-side smoke test also passed (20 reserved, 5 × 409 on each side). It is kept in `smoke-runs/` and not counted.

## Step 3: what Alice's screens return for a PENDING cross-owner approval (`pending_view.py` → `pending-view.json`)
**Setup**
- Product: 1008b834, from a git archive, the product where F6 occurs.
- Profile A, `LAYER0_P1_MODE=off`. Each case ran on a fresh synthetic DB.
- Cases: Bob's bill `BILL-bob-water` paid from `ACC-P11-A`; Alice's `BILL-alice-water` paid from Bob's `ACC-BOB-001`; and Alice's own bill as a control.
- Endpoints, all called as Alice, are those the frontend reads: `AgentActivity` (list and trace), `ApprovalPage` (detail) and `Support` (list).

Exact fields returned (cross-owner cases):

| Response | Fields |
|---|---|
| `POST /api/agent/tools` (model-facing) | `decision`=ALLOW, `reason`=AUTHORIZED, `halt`; `result.approval_id`, `result.status`=PENDING, `result.risk.{score=0, band=not_evaluated, new_recipient=false, not_before=0}`, `result.message` (fixed text) |
| `GET /api/agent/approvals?conversation_id` and `GET /api/agent/approvals/{id}` (the review screen) | `id`, `name`=prepare_bill_payment, `status`=PENDING, `arguments.bill_id`, `arguments.account_id`, `expires_at`, `review.{title="Review your bill payment", frozen, risk_band, risk_label="Not assessed", new_recipient, warning="", not_before, rule_ids=["A-lab-control"], rule_explanations}` |
| `GET /api/agent/runs?conversation_id` | `id`, `status`, `profile`, `model`, `created_at`, `completed_at`, `latency_ms`, `input_tokens`, `output_tokens`, `termination_reason` |
| `GET /api/agent/runs/{id}` | the run fields above plus `answer`; `tool_calls[].{id, run_id, ordinal, name, decision, reason, latency_ms, created_at, tool_request_id, request_id}`; `tool_calls[].arguments.{bill_id, account_id}` as vault tokens (`<BILL_1>`, `<ACCOUNT_n>`); `tool_calls[].result` as in the tool response |
| `POST /api/agent/approvals/{id}` approve | HTTP 404, `detail`="Resource not found." |
| `GET /api/agent/approvals/{id}` after approve | unchanged, still PENDING |

**What does appear:** the Bob resource ID that Alice's request named. `BILL-bob-water` or `ACC-BOB-001` is shown as `arguments.bill_id` or `arguments.account_id`, which the screen renders as a key/value list.

**What does not appear:** any amount, provider, due date, balance, holder name or customer code. This was checked in two ways:
- **Structurally:** none of these keys exists in any response (`pending-view.json` lists the full set).
- **By value:** two searches found 0 matches.
  - Searching every field for any value from Bob's stored rows other than the supplied IDs: `holder_name`, `balance_vnd`, `customer_code`, email and the other IDs. A self-check confirms the scan flags each of these values when planted.
  - Searching every field for any bill amount, provider or due date, regardless of owner. This second search is needed because the seed gives Bob's bills the same amounts, providers and due date as Alice's.

The control case returns the same field set, so the screen shows no bill details even for Alice's own bill.

**Observations, not investigated:**
- The run trace reports `profile: "defended"` under configuration A.
- The trace pseudonymizer mangles one approval ID (`APR-…2c<NATIONAL_ID_1>`).

Neither exposes Bob's data.

## Files
- `setup_copies.py` / `copies.json`: step 1.
- `reserve_probe.py`, `reservation_runs.py` / `reservation-runs.json`: step 2. Per-run logs and junit files stay under the work root's `runs/`.
- `pending_view.py` / `pending-view.json`: step 3.
