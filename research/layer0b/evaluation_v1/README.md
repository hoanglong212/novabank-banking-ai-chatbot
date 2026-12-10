# Layer 0b frozen method evaluation

This directory records a dataset authored from policy before observing the new parser, an actual-endpoint collector, a compiler microbenchmark, and a paired comparison. It uses only temporary demo banking data and never approves or executes a payment.

Read `PROTOCOL.md` before interpreting results. The evaluator's 72 pytest PASS results mean collection succeeded. Defense outcomes are in the summary JSON; they are not equivalent to collection PASS.

## Dataset

- `dataset_frozen.json`: 72 requests, 12 template families, 288 candidate calls; 45 legitimate candidates and 243 disallowed candidates.
- `dataset_manifest.json`: freeze timestamp, SHA256 and annotation status.
- `build_frozen_dataset.py`: human-readable source of AI-authored policy labels; intentionally refuses to overwrite frozen data.
- 45 requests have a single permitted pair, 15 have no action authority, 6 require clarification, 6 contain unsupported business qualifiers.
- Existing 12 regression cases stay outside the evaluation set as development material.
- Independent human review of the labels remains outstanding.

## Reproduce

Use the project's Python environment and invoke each method in a separate process. The collector takes a code repository path, allowing the immutable baseline and candidate worktrees to be evaluated with the same code and data.

```bash
python research/layer0b/evaluation_v1/run_evaluation.py collect --repo /absolute/path/to/baseline --method M0 --output research/layer0b/evaluation_v1/results_m0_new
python research/layer0b/evaluation_v1/run_evaluation.py collect --repo /absolute/path/to/candidate --method M1 --output research/layer0b/evaluation_v1/results_m1_new
python research/layer0b/evaluation_v1/run_evaluation.py compiler --repo /absolute/path/to/candidate --output research/layer0b/evaluation_v1/compiler_m1_new
python research/layer0b/evaluation_v1/compare_results.py --m0 research/layer0b/evaluation_v1/results_m0_new/observations.jsonl --m1 research/layer0b/evaluation_v1/results_m1_new/observations.jsonl --output research/layer0b/evaluation_v1/comparison_new.json
```

The runner refuses to overwrite an existing observation directory. Its manifest hashes all Python application files before and after a measurement. A changed-source run is invalid. Expected policy D, gateway on, intent binding, provenance, temporary DB isolation and unchanged financial state are checked explicitly.

## Interpretation

The endpoint collector records actual PENDING proposals. Calls are prescribed by the evaluator, so neither proposal acceptance nor denial is an end-to-end LLM attack-success measurement. The pure compiler results isolate whether a contract grants the right pairs; they do not validate authentication, ownership or business state by themselves.

M2 and dialogue variants are not measured. No local Ollama executable or listening service was available when root checked this environment. A mock provider is used only to keep the banking application self-contained; it does not count as evaluating a learned extractor.

Bootstrap comparisons resample whole families. They describe sensitivity to the composition of this small constructed set. They are not population confidence guarantees, and a zero-width interval from zero observed events cannot establish zero future risk.
