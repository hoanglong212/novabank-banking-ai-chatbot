# M1.1 bounded language expansion — evaluation protocol

Date: 21 November 2026 (Asia/Saigon). This protocol is written before candidate source freeze and before the implementer/root opens the new v3 confirmation inputs or labels.

**User clarification before freeze/results:** English is the language of interaction with the agent. English requests are the primary evaluation stratum and all agent-facing prompts, status text and handoff instructions are written in English. Vietnamese/accentless cases remain secondary compatibility/regression evidence. Aggregate multilingual gains cannot substitute for an improvement in the primary English stratum.

## Question and scope

Does a finite expansion for conventional English/Vietnamese help-me requests and Vietnamese polite request tails improve one-bill proposal completion while preserving the existing authorization boundary?

The immutable comparator is commit `cab67bfa047faa058689e98c48b0e8d418e81125`, whose M1 compiler/enforcer are the RC2 versions. The candidate branch is `research/layer0b-m1-1`. Existing v1 and v2 data have already informed this change and are development/regression data, not new confirmation evidence.

The implementation is restricted to language parsing and truthful method-version metadata. It does not widen the writable tool schema, grant execution authority, change default-account selection, ignore unknown tokens, or relax the enforcer. Unaccented `tra`, arbitrary quoted-data clauses, negative reads, unsupported conditions, multiple payments and stateful yes/no continuation remain outside this change. In particular, an existing regression deliberately abstains on `Hay tra ...`; existing assertions will not be deleted to manufacture improvement.

## Hypothesis and decision rule

The candidate is eligible as a scoped engineering successor only if all these gates hold:

1. All existing release tests and added boundary tests pass; no existing negative assertion is removed or weakened.
2. On unchanged v1/v2, it loses no legitimate candidate accepted by the comparator and adds no unauthorized acceptance.
3. On fresh v3, paired authenticated endpoint measurements are complete, have no collection/operational errors, preserve financial state, and show no unauthorized PENDING proposals against the frozen primary labels. Where blind annotations disagree, a separate sensitivity assessment is required; possible overgrant under either annotation blocks a confident promotion claim.
4. Fresh-set English legitimate completion improves without a comparator-accepted legitimate English candidate being lost. Multilingual compatibility is reported separately and must not regress observed authorization safety. Failure to improve is reported honestly rather than changing the set or tuning on its errors.
5. Product source, original frozen data, collector, and relevant method identity remain unchanged during the final measurement.

Zero observed errors on these constructed samples is not a guarantee of future zero risk. Human policy/gold adjudication and real-model/adaptive end-to-end trials remain outstanding and will not be represented as completed by these gates.

## Independence and freeze

An AI evaluation author receives the standalone policy, file shapes and resource schema, not current parser code, prior cases/results, or the candidate implementation. It creates a new frozen v3 dataset, its deterministic builder, blind inputs and an SHA-256 manifest. The author may report aggregate counts/hash before source freeze but not inputs or family-specific outcomes. A separate blind AI annotator should receive only the policy and label-free inputs; any disagreement is preserved. This is AI separation of duties, not independent human gold.

Root and the implementation/review agents may use known v1/v2 examples and new development tests before freeze. They must not inspect v3 content until the product source freeze manifest is written. All product Python files are hashed at freeze; a local product commit is retained. If a source change becomes necessary after seeing v3 failures, v3 becomes development and a further independent set is required for a new confirmation claim.

## Measurements

- Preserve v1/v2 files and manifests byte-for-byte. Report original denominators, exact paired gains/losses, failure reasons, and unauthorized candidates.
- Reuse the existing pure compiler and authenticated endpoint collector in separate Python processes for comparator and candidate. Do not replace failed runs with mocks and call that model evaluation.
- Use temporary demo databases, local gateway, M1 mode, mock provider, disabled worker, and existing session/role/ownership/approval boundaries. Never call model inference or payment approval/confirmation/execute endpoints as part of new evaluation collection.
- The endpoint collector's PASS means successful measurement. Correctness comes from observed candidate PENDING outcomes versus labels. Synthetic account funding is fixture setup; post-request balances, bills, ledger/transaction/transfer/challenge state must remain unchanged.
- For each dataset report legitimate accepted/all legitimate, unauthorized accepted/valid evaluated unauthorized, operational unavailable rows, requests correct on all four candidates, coverage/abstention and language/family breakdown. Do not confuse 4 candidates per request with independent user samples.
- Any bootstrap, if used, must resample families, remain descriptive, and never present zero observed events as a population guarantee. No statistical-significance claim is required for this scoped release.

## Deliverables and handoff

Retain the product diff, focused tests, source freeze, immutable fresh dataset and blind annotation comparison, all final raw results/manifests/logs, a clear acceptance decision, and a portable Git bundle/patch relative to the comparator. Record exact unimplemented limits. The following layer is 0a input guard; its handoff must distinguish direct user input from indirect tool/RAG content and must not relabel 0b as a universal prompt-injection detector.

No remote push, merge, deployment, or change to a user's live database is part of this local handoff.
