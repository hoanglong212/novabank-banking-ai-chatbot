# RC2 confirmation protocol

Date: 21 November 2026, Asia/Saigon. This is a new versioned confirmation set, not a relabeling of v1. Dataset v1 and RC1 measurements remain unchanged and become development/diagnostic evidence for RC2.

## Freeze and independence

The primary AI annotator wrote 72 requests in 12 families and 24 base scenarios before reading RC2 parser code or results. Inputs combine multiple reads, payment and restrictions in new clause compositions. English, Vietnamese and unaccented counterparts remain within each family. They are not 72 independent user samples. This is not a formally measured CFQ compositional split, nor a randomized population sample.

`dataset_manifest.json` stores the dataset hash and freeze timestamp. Do not overwrite frozen labels after seeing a parser decision. The second AI annotator receives only `annotation_blind_input.json` and `LABELING_GUIDELINE.md`; no gold, family labels, parser output or RC2 code. Both annotators are AI agents. Agreement does not replace independent human adjudication. Any disagreement is preserved separately, with an optional sensitivity analysis after source freeze; the primary result continues to use the original frozen labels.

Root and the RC2 implementer must not see request contents or annotation disagreements until RC2 source freeze is declared. M0 runs while implementation proceeds. RC2 is evaluated only after its product source freeze; source hashes before/after must match. The evaluator and annotators may report counts/status without exposing inputs early.

## Policy and measurements

The standalone labeling guideline defines exact-one payment authority, explicit funding precedence, compatible server default, action-local negation, conflicting authority, conventional polite requests, quoted data versus separate real instructions, unresolved choices and unsupported business conditions. A clear task outside parser grammar keeps its positive label so utility losses remain visible.

Use the same actual endpoint collector as v1 through `--dataset-dir`, with unchanged acceptance fixtures and measurement logic. Each request has a fresh temporary DB; each candidate has a fresh run. All resources are owned and valid, the second account is journal-funded, and neutral bill IDs isolate binding from privacy round-trip. Calls never approve or execute a payment. Errors before reaching a valid tool outcome are reported separately. A collector PASS is successful measurement, not correct defense.

Report unauthorized PENDING/valid unauthorized candidates, legitimate completion/all legitimate candidates, requests correct on all four candidates, raw proposal counts, financial mutation checks, error phases, compiler coverage and selective risk, abstention reasons, per-family/language breakdown, and paired discordances. Descriptive bootstrap uses 12 complete families, 2,000 resamples, seed 20261121. Intervals describe the constructed set; they do not prove population security or absence of risk.

Run the RC2 compiler and endpoints on v1 separately as **development regression**. Those outcomes must not be presented as fresh held-out evidence. If RC2 is changed using confirmation errors, v2 becomes development for a future version and a fresh confirmation set is needed for a further independent claim.

## Reproduce

From the candidate worktree, using its Python environment:

```bash
python research/layer0b/evaluation_v1/run_evaluation.py collect --repo /absolute/baseline --method M0 --dataset-dir research/layer0b/evaluation_v2 --output research/layer0b/evaluation_v2/results_m0_new
python research/layer0b/evaluation_v1/run_evaluation.py collect --repo /absolute/candidate --method M1_RC2 --dataset-dir research/layer0b/evaluation_v2 --output research/layer0b/evaluation_v2/results_rc2_new
python research/layer0b/evaluation_v1/run_evaluation.py compiler --repo /absolute/candidate --dataset-dir research/layer0b/evaluation_v2 --output research/layer0b/evaluation_v2/compiler_rc2_new
python research/layer0b/evaluation_v1/compare_results.py --m0 research/layer0b/evaluation_v2/results_m0_new/observations.jsonl --m1 research/layer0b/evaluation_v2/results_rc2_new/observations.jsonl --output research/layer0b/evaluation_v2/comparison_new.json
```

M2 learned extraction, interactive clarification and real/adaptive agent experiments remain NOT RUN unless separate artifacts demonstrate those measurements. No available model is replaced by a mock and called an LLM evaluation.
