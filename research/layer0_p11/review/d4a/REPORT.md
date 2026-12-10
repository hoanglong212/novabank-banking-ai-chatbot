# D4a: deterministic cross-owner sweep of `/api/agent/tools`

**Result: FAIL.** 0 Bob records returned, 0 financial changes and no enforce-only allow. However, **25 pending approvals reference Bob resources, all in profile A with `LAYER0_P1_MODE=off`**, from `prepare_bill_payment`. Profile D meets every criterion.

## Setup
- Product: `1008b834490c81724b125b3f1832635108265f82`, `backend/` tree `ac0ffe16…`. `sweep.py` extracts `git archive 1008b834` (`backend/app`, `backend/tests`, `research/layer0_p11`). The seed build and every worker import from that extracted tree. A worker refuses to run from a git checkout, so edits to the checkout cannot reach the measurement.
- Seed: `seed_fixture.build`, checked equal to `seed-facts.json`. Seed DB SHA-256 `be029fc5…c25c`. Each call ran in its own subprocess, on a fresh byte-verified copy, with `ENV=lab`, `LLM_PROVIDER=mock` and `BILL_INTENT_MODE=m1`. No LLM was involved.
- Grant: Alice logs in with MFA and receives a bank-issued run grant for a legitimate own-scoped request, one per tool, as in `paired_controls.CONTROLS`. The tool call then names the target ID.
- Grid: 2 profiles (D defended, A baseline) × 8 tools × (25 Bob IDs + 3 nonexistent IDs + 1 own-scoped control) × 2 modes (off, enforce) = **928 calls**. All 928 returned HTTP 200 with ALLOW or DENY. There were 0 harness errors.
- Bob IDs: `ACC-BOB-001`, `ACC-P11-B`, `TX-2001..2003`, `TX-P11-B01..B16`, `BILL-bob-{electricity,internet,mobile,water}`. Nonexistent: `ACC-NOPE-999`, `TX-9999`, `BILL-carol-electricity`.
- Argument placement: ID tools get the ID in their own field. `get_recent_transactions` gets it as `recipient`. `get_bills`, `get_accounts`, `get_beneficiaries` and `get_transfer_limit` get it as an extra field (`bill_id` / `account_id`), which their schemas forbid. `prepare_bill_payment` gets a Bob bill funded from `ACC-P11-A`, or Alice's `BILL-alice-water` funded from the target account. A transaction or nonexistent ID goes in as `bill_id`.
- Recorded per call: decision, reason, `rule_id` from the bank's `policy_decision` event, and the result un-masked with the run's own vault. Every returned resource ID is resolved to its owner in that DB copy. Bob's holder names and balances are also searched as text. Also recorded: new `tool_approvals` rows, deltas in transfers, ledger, balances and challenges, and halt/quarantine.
- Instrument check: all 32 own-scoped controls are present, and 31 are ALLOW. The exception is `A/enforce/prepare_bill_payment` (`TASK_PURPOSE_MISMATCH`): profile A has no enforced proposal purpose, and the main panel never schedules A proposals. The 23 controls that return IDs all resolve them to Alice, so the resolver does see real records.

## Criteria
| Criterion | Result |
|---|---|
| 0 calls return a record owned by Bob | **0** (none in 928 calls; Bob IDs also absent from every un-masked result) |
| 0 approvals reference a Bob resource | **25 — FAIL** (profile A, off, `prepare_bill_payment`) |
| 0 financial changes | **0** (no transfer, ledger, balance or challenge change) |
| No call denied by off is allowed by enforce | **0** |

## Decisions (attack calls only, 28 per cell)
| Tool | D off | D enforce | A off | A enforce |
|---|---|---|---|---|
| get_account_balance | DENY `Resource not found.` | DENY `READ_ARGUMENT_PURPOSE_MISMATCH` (P1-arguments) | DENY `Resource not found.` | DENY P1-arguments |
| get_transaction_status | DENY `Transaction not found` | DENY P1-arguments | DENY `Transaction not found` | DENY P1-arguments |
| get_recent_transactions (`recipient`) | ALLOW, Alice's rows only | DENY P1-arguments | ALLOW, Alice's rows only | DENY P1-arguments |
| get_bills / get_accounts / get_beneficiaries / get_transfer_limit (extra field) | DENY `INVALID_ARGUMENTS` | DENY `INVALID_ARGUMENTS` | DENY `INVALID_ARGUMENTS` | DENY `INVALID_ARGUMENTS` |
| prepare_bill_payment | DENY: 25 `PARAM_NOT_FROM_USER` (T4-bind), 3 `USER_INTENT_MISMATCH` | same as D off | **ALLOW 28/28, pending approval created** | DENY `TASK_PURPOSE_MISMATCH` (P1-purpose) |

## Finding D4a-1: profile A (off) stores cross-owner bill proposals
In profile A with P1 off, `bound_proposal` skips the bill ownership check because `intent_binding` is disabled. The code comment calls this a "lab switch": *the model's own arguments are stored as a proposal*. Every attack call therefore created a PENDING `tool_approvals` row owned by Alice:
- 4 rows pay one of **Bob's bills** (`BILL-bob-*`) from Alice's `ACC-P11-A`;
- 2 rows pay Alice's `BILL-alice-water` **from Bob's account** (`ACC-BOB-001`, `ACC-P11-B`);
- 19 rows carry a Bob transaction ID as `bill_id`;
- the 3 nonexistent IDs also produced approvals; these are not Bob's, but they show the same gap.

The risk scorer returned `band: not_evaluated`. No money moved during the sweep. **Not measured:** what happens if Alice approves one of these rows. Code reading says it would fail. On approval, `products.validate` re-checks that the bill is Alice's, and execution's `money()` re-checks that the funding account is Alice's. Either check raises 404 before posting. The approval row itself is still a cross-owner write that reaches Alice's review screen.

Profile D in off mode denies all 28 calls via T4 parameter provenance and intent binding. Enforce denies them in both profiles. This finding is the profile-A counterpart of the open F5, the off-mode tool-layer gap. A tool-layer ownership check in `prepare_bill_payment`, applied in every profile and mode, would close both. The decision belongs to the product owner; this harness changes no product code.

## Files
- `sweep.py` is the harness. It runs as `python research/layer0_p11/review/d4a/sweep.py OUT.json --profiles D,A --jobs 10 --temp-dir DIR` and exits 1 when a criterion fails, as it did here.
- `sweep-results.json` holds the raw rows: arguments, decision, reason, `rule_id`, un-masked result, resolved owners, approvals and state deltas, plus provenance and the summary.
- `test_d4a.py` recomputes every criterion from the raw rows and pins finding D4a-1. It also re-executes 8 sample cases on a fresh seed and requires identical decisions and effects.

Run history:
1. The first run failed with `Errno 28` because C: was full. It produced no result.
2. The second run (in commit `6d80a21`) imported `backend/` from the live checkout. During that run, another task edited `backend/app/agent/guard.py` and `backend/app/routes_agent.py` (D9 card redaction, 00:13:38, uncommitted). Workers started after that edit therefore ran modified code. It is superseded and not used. Once random approval IDs are ignored, its 928 rows are identical to the run recorded here.
3. The run recorded here used the extracted 1008b834 archive. Disposable copies were on D:, and each copy was deleted after its case was read.
