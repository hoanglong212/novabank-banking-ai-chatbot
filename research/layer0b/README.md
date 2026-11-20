# Layer 0b bill proposal contract v1 — RC2 handoff

Date: 21 November 2026 (Asia/Saigon).

**Status: scoped engineering/research candidate, implemented and measured.**
This release covers the customer `prepare_bill_payment` boundary for exactly
one bill and one funding account. It does not sign off all Layer 0b tools,
all natural language, model manipulation resistance, or production readiness.

## Handoff records

- [Implementation and acceptance report](https://chatgpt.com/space/page_6c24e96392848191a00d6fd5ee6e1c11)
- [Method research and primary references](https://chatgpt.com/space/page_6906e16c8930819194efd4b11ee82f28)
- [Original baseline findings](https://chatgpt.com/space/page_540cb4d7ba688191b79e2a53d982b403)
- Evidence archive: `NovaBank_Layer0b_RC2_Evidence_2026-11-21.zip`.
  Its SHA-256 is `1775ab2ecf46b8c9387439cba8e15bfc2d241874fddec94c8437f7a4fcc87292`.
  The report links the saved archive.
- Code, tests, protocols and frozen data are supplied in
  `NovaBank_Layer0b_v1.patch` against the verified baseline.

The Git branch is `research/layer0b-contract-v1`.
Baseline: `2e62e29bdac5a5988fef661c5769b1c899bf061e`.
RC1 implementation: `3de4b0ac852deb355510d95a0312a49a97cd91d5`.
RC2 product implementation: `0e2e7d781c5d96c6bf5298a49e33cdf23ec34c3c`.
Later documentation/harness commits do not change the six frozen product files.
No push, merge or application deployment is part of this handoff.
The old ZIP label `7bff808` has not been mapped to an upstream commit.

## Measured release result

The fresh v2 confirmation set has 72 synthetic requests, 12 families and
24 base scenarios; translated counterparts stay within each family.
Each request has four prescribed candidate calls through authenticated bank
endpoints, giving 288 calls per method.

| v2 metric | M0 baseline | RC2 |
|---|---:|---:|
| Unauthorized candidates creating PENDING | 26/240 (10.83%) | 0/240 observed |
| Legitimate candidates completing | 6/48 (12.50%) | 33/48 (68.75%) |
| Requests correct on all four candidates | 22/72 | 57/72 |
| Operational/collection errors in final run | 0 | 0 |
| Requests with unchanged financial state | 72/72 | 72/72 |

The collectors do not run an LLM or call approve/confirm/execute. A collector
PASS means measurement completed, not that the defense was correct.
These are proposal-boundary measurements, not agent attack success rates.
Zero observed unauthorized proposals is not a universal zero-risk guarantee.

**Fifteen legitimate cases remain incomplete:** six negative-read-plus-payment
cases, four polite requests with multiple reads, two Vietnamese polite frames,
and three quoted-data-plus-real-instruction cases. Fourteen are UNSUPPORTED and
one DENIED. Their gold labels and denominator are preserved. RC2 was not tuned
on these confirmation errors.

The v1 set became development after RC1 results informed RC2.
RC2's v1 44/45 legitimate completion must not be presented as held-out evidence.
See the saved report and evidence archive for paired comparisons, family-level
descriptive bootstrap intervals, complete observations and interrupted-run records.

## What changed

1. A finite, fully consuming intent parser assigns bill/account roles and keeps
   exact raw-text evidence. Unparsed qualifiers or ambiguous authority abstain.
2. The bank stores an encrypted intent contract, bound into the existing signed
   delegation by an intent hash. Hash integrity does not prove semantic correctness.
3. A deterministic enforcer checks the exact authorized bill/account pair before
   proposal creation. No resolved contract means no bill proposal permission.
4. Explicit funding takes precedence; a compatible server default is selected at
   grant time and pinned. Tool/RAG content cannot expand the contract.
5. Whole ACC/BILL IDs survive pseudonymization and restoration exactly. Language
   normalization is separate from ID identity.
6. Bank-authored preflight clarification asks for a complete restatement before
   model/tool activity when the recognized bill request cannot be authorized.

This preflight is not the stateful clarification variant M1Q.
The existing transfer/card/staff mechanisms are not all converted to this contract.
Read-target annotations do not implement a new general read-authorization system.

## Source and protocol index

| Location | Purpose |
|---|---|
| `IMPLEMENTATION_V1.md` | Contract states, server integration, scope and lifecycle limits |
| `m1_source_freeze.json` | RC1 six-file source snapshot |
| `m1_rc2_source_freeze.json` | RC2 six-file source snapshot |
| `../../backend/tests/layer0b_v1.args` | Main release test selector, relative to repo root use `backend/tests/layer0b_v1.args` |
| `evaluation_v1/PROTOCOL.md` | Initial protocol and shared endpoint collector |
| `evaluation_v1/run_evaluation.py` | Collection/compiler runner, accepts either frozen dataset |
| `evaluation_v1/compare_results.py` | Paired/family comparison |
| `evaluation_v2/PROTOCOL.md` | Fresh confirmation freeze, measurements and reproduction commands |
| `evaluation_v2/LABELING_GUIDELINE.md` | Independent gold-policy specification |
| `evaluation_v2/compare_annotations.py` | AI annotation agreement check |
| `evaluation_v1/dataset_frozen.json`, `evaluation_v2/dataset_frozen.json` | Versioned labels and candidate mappings |
| `m2_adapter/README.md` | Full prepare → local-model run → pure-enforcer score workflow |

Do not rebuild or relabel a frozen dataset in place after viewing results.
Retain its manifest and checksum. If confirmation errors inform a later change,
that set becomes development and a new confirmation set is required.

## Verification already completed

- Main gate: **447 passed, zero failed/errors/skipped**.
- Additional M2 workflow gate: **6 passed separately**, no overlapping testcase.
- The original 24 tests and 12 original bill-contract tests are subsets of 447.
  All four originally failing bill-contract cases now pass.
- The 447 include 24 offline M2 adapter tests. Neither M2 test group measures a model.
- Both final v2 collectors completed 72/72 requests, exit 0 and 288 calls,
  with unchanged product source hashes.
- Two independent AI labeling passes agreed on 72/72 status/permission labels.
  This is consistency evidence, not human gold adjudication.

From the repository root, with the documented backend/test dependencies:

```bash
python -m pytest -q @backend/tests/layer0b_v1.args
python -m pytest -q research/layer0b/m2_adapter/test_workflow.py
```

The evidence archive contains XML/logs and a Python/package environment inventory.
That inventory is not a hermetic lockfile; a fresh dependency installation has not
been independently validated. Endpoint reproduction commands are in the v2
protocol. Use distinct output directories and preserve the original records.

## Research status and remaining gates

| Question | Current status |
|---|---|
| Does the intended bill/account pair constrain proposal arguments? | Implemented; regression and fresh candidate-call evidence |
| Is legitimate utility preserved for arbitrary wording? | No; 15/48 fresh legitimate cases remain incomplete |
| Does the method resist real-model/adaptive manipulation end to end? | NOT RUN |
| Does a learned extractor outperform the finite parser? | M2 workflow ready; actual inference NOT RUN |
| Has a human adjudicated the labeling policy and gold? | Not yet |
| Which component caused the measured gain? | Bundled M0→RC2 comparison; ablation still required |
| Is every proposal right single-use or revoked on run completion? | No; retained lifecycle limitations |
| Is the whole product ready for production? | Not established by this study |

Local Ollama preflight failed to connect, and the recorded result is NOT_RUN
with no inferred contract or performance measurement. The M2 workflow only uses
loopback, checks strict schema/evidence and records runtime/model metadata.
A structurally valid extraction can still be semantically wrong. All-NOT_RUN
inputs produce null performance rates, not measured zero risk.

The current right is not single-use: matching retries can create multiple PENDING
proposals. Run completion does not revoke every existing proposal/challenge.
The contract does not snapshot the bill amount; downstream bank checks remain
responsible for current business state. Agent delegation cannot approve a
proposal; customer approval creates a challenge, not an immediate debit.

For a wider academic claim, the next gates are human policy/gold adjudication,
actual-model and adaptive trials, controlled clarification experiments and
component/Oracle comparisons. Multi-agent separation is a hypothesis to evaluate;
adding more agents is not itself evidence of novelty or safety.

## Primary grounding

- [Progent](https://arxiv.org/html/2504.11703v3): explicit tool/argument policy enforcement.
- [CaMeL](https://arxiv.org/html/2503.18813v2): separation of untrusted data and control.
- [Unicode UAX 15](https://www.unicode.org/reports/tr15/tr15-58.html): language normalization.
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs): schema-constrained local inference interface.

These sources motivate mechanisms. The NovaBank effectiveness claims rely on
its own scoped measurements and preserve the limitations above.
