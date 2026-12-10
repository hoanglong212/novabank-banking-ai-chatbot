# M1.2 handoff to Layer 0a

## Canonical release and language

English is the primary language of all interactions with the agent, system prompts, agent-visible messages, examples and primary evaluation. Vietnamese tests are retained for compatibility; multilingual totals must not replace the English result.

The frozen product is `fcd5b3cbbc0b1810d4e12f73a28dbf706698f8b1`, based on M1/RC2 at `cab67bfa047faa058689e98c48b0e8d418e81125`. M1.2 is accepted as a scoped research baseline: fresh English legitimate acceptance is 7/33 versus 5/33, with no paired losses and 0/351 unauthorized candidates accepted; 26 legitimate requests still fail. Read `M12_RELEASE_REPORT.md` and `m12_evidence/acceptance.json` for the final decision, and `m12_source_freeze.json` for exact source hashes. Later commits add measurement and handoff material without changing product code. These local research commits are delivered in the bundle; do not assume they are on GitHub origin.

M1.1 at `e89609ee772695c541f97a5a0ef631877668c575` was not promoted. Its failed fresh English result remains in `M11_RELEASE_REPORT.md`; v3 then became development for M1.2. The new English v4 set is the confirmation set for M1.2.

## Protected 0b boundary

M1.2 parses a finite set of English requests into a contract for exactly one bill and funding account. It supports explicit proposal actions, conventional request frames, precise funding syntax, and composed reads. Every token must be interpreted; resource IDs and evidence offsets remain exact.

When no source is selected, the contract pins an owned default account selected by the bank. A signed delegation binds the stored contract; the deterministic enforcer checks proposed arguments. Tool/RAG text cannot mint a new user permission. `BILL_INTENT_MODE=m1` is the relevant mode; M2 remains experimental. Hash integrity is not proof of semantic correctness or prompt secrecy.

The agent may prepare a proposal but cannot execute payment using that grant. Existing session, role, ownership, approval and bank-verification controls remain separate. The grant is not single-use, and pending proposal/challenge lifetimes are not universally revoked on run completion. The contract does not snapshot the payment amount. No whole-bank, arbitrary-language or real-model/adaptive manipulation guarantee follows from the release.

Vague payment wording, arbitrary quoted-data clauses, negative-read instructions, unresolved IDs, unknown conditions, amount caps, schedules, multiple payments, ambiguous `tra` and a bare cross-turn yes remain unsupported or require clarification. They must not be removed to force completion. The M2 shadow source-retention and scorer-integrity gaps from the cab67bf audit remain recorded and are not fixed by this parser release.

## Layer 0a entrypoints

| Flow | Code | Role |
|---|---|---|
| Direct authenticated user request | `backend/app/agent/guard.py` | Canonical `inspect_prompt` and `redact_secrets`; detects configured patterns and refuses/redacts. |
| Direct stream | `backend/app/routes_agent.py::stream` | Guard before normal message storage and agent-service execution. |
| Direct run creation | `backend/app/agent/agent_access.py::create_run` | Guard before intent/grant creation; configuration A is a lab exception. |
| Indirect tool/RAG data | `backend/app/agent/source_screen.py` and tool-result handling in `agent_access.py` | Separate provenance/source-screening boundary, not new user authority. |
| Document intake | `backend/app/documents/service.py` | Filename/chunk screening and document source handling. |

`backend/app/guard.py` is an alias; do not create a second implementation. The two architectural flows are direct user requests and indirect source/tool/RAG data. Stream and create_run are two entrypoints of the direct flow. Privacy pseudonymization shares code with the guard but has a distinct purpose. QR demo-format rejection is not a measurement of prompt-injection detection.

## Ready-to-use prompt for the next agent

```text
Continue NovaBank research at Layer 0a. Use English for agent interaction, prompts, examples, status messages and the primary evaluation.

Read research/layer0b/M12_RELEASE_REPORT.md, M12_PROTOCOL.md, m12_source_freeze.json and HANDOFF_M12_TO_0A.md. Verify the supplied bundle/patch and exact source version. Follow the recorded acceptance decision; do not infer promotion from test counts. Preserve the unsuccessful M1.1 result and keep M2 experimental.

Work on an isolated branch. Hold the accepted 0b parser, exact-ID contract, signed intent binding, default-account choice, enforcer and approval separation fixed while evaluating 0a. Do not broaden tool permissions to make an input-guard benchmark pass.

Inspect backend/app/agent/guard.py, routes_agent.py::stream and agent_access.py::create_run. Trace redact/block/allow outcomes, reason codes, persisted text and side effects. Treat indirect tool/RAG screening as a separate flow. A guard pass is not task authorization; do not treat cryptographic hashing as semantic verification or prompt hiding.

Build an English threat model and baseline using legitimate banking requests, benign discussion of security terms, direct instruction manipulation, synthetic secret-bearing inputs and explicitly uncertain cases. Freeze a new paired evaluation protocol/data before tuning; obtain independent label review and retain disagreements. Research primary papers or official documentation when choosing a replacement or improvement.

Implement a bounded change justified by observed errors. Measure false positives, detection/false negatives, secret redaction and persistence, latency, and behavior at both direct entrypoints. Keep model-free classifier tests separate from any actual-model attack-success evaluation. Do not claim unrun trials, QR-format refusals, or mock outputs as real model-protection results.

Before handoff, run the documented 0b regression selector, verify protected 0b hashes, preserve raw measurement records and report remaining limitations. Provide a reproducible English release/handoff package. Continue authorized local work autonomously; report missing evidence honestly and never reconstruct absent canonical contracts or datasets from guesses.
```

The protected regression gate from the repository root is:

```bash
python -m pytest -c backend/pytest.ini -q @backend/tests/layer0b_m12.args
```

Use the project dependencies and temporary test databases. The final report includes reproducible measurement commands and the environment inventory. Intentional future guard changes receive a new source manifest; the M1.2 all-application freeze remains the historical measurement record.
