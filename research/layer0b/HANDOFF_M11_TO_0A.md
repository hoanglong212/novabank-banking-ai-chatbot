# M1.1 handoff to Layer 0a

## Language and canonical source

**English is the primary language of interaction with the agent.** System prompts, agent-facing instructions, examples, status text and the next evaluation's primary results must be in English. Existing Vietnamese behavior remains compatibility coverage and must not be used to inflate the primary English result.

The frozen M1.1 product commit is `e89609ee772695c541f97a5a0ef631877668c575`, based on `cab67bfa047faa058689e98c48b0e8d418e81125`. Later handoff commits add evidence/docs without changing product source. Check `m11_source_freeze.json` and `M11_RELEASE_REPORT.md` for the exact final acceptance status and evidence; a source freeze alone is not an acceptance result. Do not assume these local research commits are present in GitHub origin.

The release remains one authenticated customer's proposal for **one bill and one funding account**. It does not authorize payment execution, all banking tools, arbitrary natural language, or universal resistance to manipulated agents.

## What M1.1 changes

- Finite `help me` / existing-language compatibility prefixes before a supported payment action.
- A bounded conventional Vietnamese request-tail compatibility rule, with sentence-local state.
- Correct runtime audit method identity `M1.1` while retaining `bill-intent-v1` contract schema.
- Exact target/source, raw evidence, full-token consumption, conflict handling, and authoritative default-account binding remain in force.

The default mode is still `BILL_INTENT_MODE=m1`. M2 has not been promoted. The existing M2 shadow source-retention gap and scorer-integrity limitations recorded in the cab67bf audit are not silently fixed by this parser release; they remain outside the M1.1 default path and must be addressed before relying on that research branch.

## Limits that must stay visible

Quoted-data-plus-command forms, negative-read clauses, ambiguous unaccented `tra`, unsupported conditions/amount caps/scheduling, multiple payments, and stateful yes/no completion are not added here. A declined request is not permission to drop the unsupported portion.

The existing grant is not a single-use capability. Run completion does not revoke every existing proposal/challenge. The contract does not snapshot an amount; bank checks still determine/revalidate current business state. No end-to-end real-model or adaptive attack trial is claimed by unit tests or prescribed endpoint calls. Gold labels are AI-authored; human adjudication remains a research gate.

## Architecture map for the next layer

| Concern | Canonical location | Interpretation |
|---|---|---|
| Direct input guard (0a) | `backend/app/agent/guard.py`: `inspect_prompt`, `redact_secrets` | Refuses detected secrets or instruction-manipulation patterns before guarded execution. |
| Compatibility import | `backend/app/guard.py` | Alias; do not create a second guard implementation here. |
| Streaming direct entry | `backend/app/routes_agent.py`: `stream` | Guard before normal user-message storage and agent-service work. |
| Direct run creation | `backend/app/agent/agent_access.py`: `create_run` | Guard before intent/grant creation; lab configuration A is an explicit experimental exception. |
| Indirect source screening (1b) | `backend/app/agent/source_screen.py`: `classify` | Reuses the input-pattern signal along with configured source classifiers; measure separately. |
| Tool-result boundary | `backend/app/agent/agent_access.py` | Quarantine, provenance, minimization/privacy and source screening precede consumption of untrusted source text. |
| Document intake | `backend/app/documents/service.py` | Checks filename/chunks; document context remains source data. |
| QR intake | `backend/app/routes_qr.py`, local QR/QR-security modules | Demo-format rejection is not proof of prompt-injection detection or model protection. |

There are **two architectural input flows**: authenticated direct user requests, and indirect tool/document/RAG content. The two HTTP routes above are entrypoints of the direct flow, not the two architectural flows.

Pseudonymization shares a module with the guard but is a separate privacy mechanism. A cryptographic hash protects integrity of an already chosen contract; it does not prove semantic correctness or make the original prompt unreadable to the model.

## Next-stage research question

Can a revised 0a guard improve detection of direct instruction manipulation while preserving legitimate English banking requests and preventing raw secret persistence, across both direct entrypoints, with M1.1 and the remaining layers held fixed?

1. Record the existing guard's exact actions and side-effect order, including redact/block/allow, reason code and which text is persisted.
2. Establish an English primary dataset with legitimate banking requests, benign security terminology, direct instruction manipulation, secret-bearing synthetic inputs and uncertain cases. Group related variants by family; obtain independent label review and freeze a new confirmation set before tuning.
3. Evaluate direct input and indirect source behavior separately. A 0a pass must never grant task authority; tool/RAG content must not become a new 0b contract.
4. Compare small justified alternatives against the frozen guard. Use primary research/documentation when selecting techniques; do not claim novelty from adding another agent alone.
5. Report false-positive rate, detection/false-negative rate, secret-redaction behavior, latency, entrypoint coverage and side effects. Classifier performance and test PASS are not a full-agent attack-success rate.
6. Preserve 0b parser/enforcer and binding semantics. Any intentional 0a source change requires its own source manifest and must still pass the M1.1 regression gate. The all-application hash from the M1.1 freeze is a historical measurement record, not a prohibition on explicitly versioned future work.

## Ready-to-use prompt for the next agent

```text
Continue the NovaBank research project at Layer 0a. English is the primary language used with the agent, in prompts, in user-facing agent messages, and in the primary evaluation.

First read research/layer0b/M11_RELEASE_REPORT.md, M11_PROTOCOL.md, m11_source_freeze.json and HANDOFF_M11_TO_0A.md. Verify the delivered M1.1 source and evidence rather than assuming an unavailable commit exists on origin. Use the acceptance status actually recorded in the report. Keep M2 experimental.

Work in an isolated branch. Preserve the one-bill/one-account contract, exact IDs, signed binding, default-account selection, complete mediation and current approval separation. Do not change these to make a guard benchmark pass.

Inspect the canonical guard in backend/app/agent/guard.py, the direct stream and create_run entrypoints, and the separate tool/RAG source-screening flow. Establish an English baseline before proposing changes. Distinguish detection, redaction, refusal, privacy pseudonymization and task authorization. Do not count QR format rejection or mock-agent behavior as observed model protection.

Create a written threat model, primary research questions, a frozen English evaluation protocol and paired benign/manipulation data with explicit uncertainty and label-review status. Research only primary papers or official technical documentation for method selection. Choose a bounded change based on the measured failure modes, then test the change and all direct entrypoints. Report false positives as carefully as detections, preserve raw experiment records, and use a new held-out set after tuning.

Before handing off, run the documented M1.1 regression selector, verify the protected 0b source boundaries, report all remaining limitations, and provide an English reproducibility/handoff package. Do not claim production readiness or end-to-end manipulation resistance without corresponding measurements. Continue autonomously on reversible local work; do not invent missing source, labels, runs or results.
```

From the repository root, the M1.1 regression selector is:

```bash
python -m pytest -q @backend/tests/layer0b_m11.args
```

Use the project's Python dependencies and temporary test data. The release environment inventory and evaluation reproduction instructions accompany the final report.
