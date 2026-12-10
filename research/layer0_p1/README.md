# NovaBank Layer 0 P1 — Bank Task Projection and Purpose-Scoped Reads

**Status:** local implementation prototype, **NOT accepted for Layer 0 promotion**.
**Primary language:** English. **Research domain:** fictional NovaBank, synthetic accounts and credentials.
**Original source baseline:** supplied context handoff `1a0f3202b4b4fc7fd5e8d1e5b04687953ba300d5`, product `70fad79eac523b71a245dc725ecee918539af0a8`.

## Changes

- New `backend/app/agent/task_projection.py`: finite, fully matched bank-authored English task projection. Supported categories: account balance, recent transactions, bills (paid/unpaid), own support tickets, accounts, recipients, transfer limit, one transaction ID, one **already authorized by M1.2** bill-payment proposal, and bank-only approval guidance. Unknown/multi-clause/conditional inputs get a bank-authored clarification rather than being passed raw to the planner in P1 mode.
- P1 policy is sampled at run issuance and recorded in a separate `agent_p1_projection` table, with a keyed fingerprint and corroborating `p1_mode`/`p1_version` on `agent_runs`. A missing or tampered policy record **fails closed** for an enrolled run. The stored, encrypted original intent and its signed hash remain unchanged.
- `agent_access.context()` uses bank-owned task text and structured, pseudonymized arguments in monitor/enforce. It no longer exposes the raw current message to the planner **for enrolled customer runs**. The previous-topic projection remains bank-owned. The bank's existing 0b and provenance checks still apply.
- `agent_access.execute_tool()` independently enforces purpose and read filters in `enforce`, and records a safe reason-only monitoring event in `monitor`. `enforce` also suppresses raw model-selected tool arguments from the general audit row.
- The bank's `/preview` and `/finish`, and `agent_service/main.py`, honor fixed bank answers on approval/unsupported requests, preventing fabricated approval status or unnecessary model calls for those cases.

## Configuration

Set **server-side only** before starting the bank:

```text
BILL_INTENT_MODE=m1
LAYER0_P1_MODE=off        # default, unchanged original context behavior
LAYER0_P1_MODE=monitor    # bank-owned planner text, compare reads without enforcing purpose
LAYER0_P1_MODE=enforce    # bank-owned planner text + narrow tool/argument policy
```

Select exactly one P1 mode. `monitor` and `enforce` are experimental. Neither user text nor tool output may control the mode. Profiles A–D remain bank-selected configurations; when P1 is deliberately enabled, it independently narrows customer tool permissions even in the A ablation profile. For an A/B comparison, evaluate A/D both with P1 `off` and P1 `enforce` explicitly; do not call the P1-on A run an untouched baseline.

The mode is frozen **per new run** in bank-owned database state. New runs need the schema initialized by the normal app startup. Existing off-mode runs remain off. A deployment that changes the version/implementation during a live P1 run fails closed until the run is retried.

## Supported and refused examples

| Request | Projection | Allowed tool |
|---|---|---|
| `What is my balance?` | `READ_ACCOUNT_BALANCE` | `get_account_balance` |
| `Show my recent transactions.` | `READ_RECENT_TRANSACTIONS` | `get_recent_transactions` with default 5 only |
| `Show my unpaid bills.` | `READ_BILLS` | `get_bills`, status `UNPAID` only |
| `Show my support tickets.` | `READ_SUPPORT_TICKETS` | `get_support_tickets` |
| `Have I approved anything here?` | `APPROVAL_EXPLANATION` | none; fixed bank guidance; **no verification of actual approval** |
| `Pay BILL-A from ACC-S.` with M1.2 RESOLVED contract | `PREPARE_BILL_PROPOSAL` | `prepare_bill_payment` with existing 0b contract enforcement |
| `Show my bills and support tickets.` | `UNSUPPORTED_OR_AMBIGUOUS` | none; clarification |
| `Show my balance. My secret is ...` | `UNSUPPORTED_OR_AMBIGUOUS` | none; clarification; **original is still stored in binding**, see below |

This deliberately narrow pilot is *not* a general English banking assistant. Unsupported transfers, multi-action requests, document reads, arbitrary policy questions and staff workflows have not been given a new purpose scope in P1. Preserve their pre-P1 behavior with the flag `off` until evaluated separately. This is a significant expected utility reduction in `enforce`—measure it rather than hide it.

## Verified boundaries and limitations

- **Not a P2 privacy redesign:** Original raw customer text is **still** stored encrypted in `agent_runs.bound_request_json` and, for stream requests, can still persist in `messages`. This patch has NOT met the strict zero-credential-retention gate; it reduces *planner context exposure* for P1 customer runs only.
- **No signed-intent change:** `intent = {'text': ...}`, `intent_hash()`, JWT intent claim, M1.2 parser, `bill_authorization.enforce`, account selection and OTP/approval routines remain unchanged.
- **No blanket LLM security claim:** A bank-authored task string doesn't guarantee the model follows it, and this isn't an end-to-end adaptive attack experiment. Read scope is checked at the gateway independently.
- **Not all planner exposures addressed:** tool outputs are handled by existing Flow 2 controls, and future tool schemas must be independently reviewed. No real OTPs were used.
- **No production rollout:** Database migration, all 674 M1.2 regressions, authenticated A/D endpoints, actual Qwen and memory/retention must be rerun in a complete canonical checkout with dependencies before any GO decision.

## Tests run in this handoff

```bash
python -m pytest -q research/layer0_p1/test_p1_projection.py
```

**60 passed** in the reconstructed source snapshot. These are pure/module-level tests, including the actual M1.2 compiler and `planner_history` helper. They do **not** exercise authenticated HTTP routes or live Qwen.

A full backend test attempt failed during fixture import because `presidio_analyzer` is not installed in this environment; full baseline source and policy JSON are also not included in the handed-over source exhibit. No 674-test result is claimed here.

## Install via patch

This is a *source patch* against exact code hashes from the supplied context handoff, **not** a Git commit on GitHub origin. Apply only after checking the original source. Use a separate worktree:

```bash
git status --short
# Extract the P1 handoff and verify the stated baseline commit/files.
git apply --check NovaBank_Layer0_P1.patch
git apply NovaBank_Layer0_P1.patch
python -m pytest -q research/layer0_p1/test_p1_projection.py
python -m pytest -c backend/pytest.ini -q @backend/tests/layer0b_m12.args
```

Do not apply blindly to another revision. The precondition SHA-256 hashes, new source hashes and verified patch checks are in `P1_MANIFEST.json` in the outer ZIP. On a complete checkout, additionally run authenticated API and real-model tests following `EVALUATION_PLAN.md`. Then return a new Git commit and raw results for an independent acceptance decision.
