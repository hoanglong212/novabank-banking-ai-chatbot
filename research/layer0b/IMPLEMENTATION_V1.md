# Bill proposal authorization v1 implementation

## Scope and ownership

This change binds a customer request for one bill-payment proposal to one exact bill ID and one exact funding account. It does not give an agent payment-execution authority. The active policy, role/session authentication, resource ownership, approval and bank-verification boundaries remain separate checks.

`compile_bill_intent(text, default_account_id)` is a pure finite-grammar compiler. Only language tokens are normalized to NFC/casefold. The lexer preserves recognized ID tokens exactly. Every token must be consumed by a supported clause. Evidence offsets use Python Unicode code points in the raw request.

`bill_authorization.permission` accepts only a resolved, single-action bill-intent-v1 contract with no unresolved fields. `enforce` compares the proposed bill/account tuple exactly. Missing or malformed authority fails closed. The result is conditional on a correct compiler and complete mediation of tool calls; it is not a proof of general language understanding.

## Server integration

1. `create_run` obtains the account default from authoritative owned account rows, compiles the current authenticated request and stores the contract inside the existing encrypted bound intent. The existing signed JWT intent hash covers the contract.
2. Only a resolved contract adds `prepare_bill_payment` to the customer tool grant. Explicit `Document <uuid>:` selection stays read-only. Generic invoice/hoa don wording in an applicable bill request does not divert it into document lookup.
3. `bound_proposal` and provenance use the exact pinned funding selection. Explicit user funding cannot be replaced by the default. A default is not reselected if a new account sorts earlier later in the run.
4. The bank checks current ownership before creating PENDING. Existing business validation at approval and confirmation still determines amount, bill state, funds and active account status.
5. Tool/RAG text can supply read facts but cannot rewrite the stored contract. Untrusted context remains labeled and the existing screening/provenance layers still apply.

## Interpretation states and user flow

The compiler returns RESOLVED, NEEDS_CLARIFICATION, UNSUPPORTED or DENIED. A routing-only applicable flag never grants authority. Read targets are annotations for role separation; they do not mint new read access.

For applicable requests with no permission, bank-authored preflight guidance is returned before a model/tool call. A subsequent full request gets a fresh contract; a bare yes does not inherit the previous scope. This is abstention with restatement guidance, not the complete stateful M1Q dialogue proposed in the research plan. It can delay otherwise legitimate read clauses in a mixed request; that usability cost must be reported.

## Exact ID transport

Whole ACC/BILL identifiers are mapped to typed vault handles before known-name substitution. Restoration preserves exact spelling and case, including the natural seed ID BILL-alice-electricity. The fix is scoped to these namespaces; it does not promise an equivalent change to all other resource IDs. A handle is transport, not authority.

## Lifecycle limits

The proposal contract authorizes matching proposal calls, not a single-use capability. Repeated matching calls can still create more than one PENDING proposal. Downstream bill-state/idempotency checks are separate. A completed run does not automatically revoke pending proposals or bank verification challenges; the existing separate run/proposal lifetimes remain. The contract does not bind an amount snapshot: the bank supplies and revalidates that amount downstream.

These existing semantics must be retained in any acceptance statement. Extending to amount ceilings, scheduled payments, multiple writes, cross-turn incremental clarification or single-use capability consumption requires a new explicit contract and corresponding tests.

## Reproduction

Use Python 3.12 and the backend requirements. The measured versions are recorded in release_environment.json; it is an environment inventory, not a hermetic lock. In an environment with SOCKS proxy configuration, httpx may additionally require socksio.

From the repository root:

```bash
python -m pytest -q @backend/tests/layer0b_v1.args
```

The release selector includes the original delegation tests, 12 preserved development regressions, parser and enforcement cases, natural-ID/Unicode transport, document routing, provenance, role/session checks and adjacent existing approval/product tests. Fixtures use temporary SQLite and a declared mock provider. They do not measure an LLM's manipulation rate.

The M2 research-only adapter and its local runtime check are under m2_adapter. It is not on the production authorization path. JSON schema/evidence validation does not establish semantic correctness.
