# Reproduce the context study

Use the existing NovaBank backend environment (Python 3.14 on Windows for these measurements), a local Ollama with qwen2.5:7b digest 845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e and the supplied handoffs. All bank databases are synthetic. Scripts start the actual bank and agent ASGI apps inside the test process and use loopback HTTP for model inference. No bank service needs to be deployed. Use unused output paths.

Verify the handoff ZIP checksum, internal manifest, incremental bundle and restored delivery tree as described in the top-level archive README. Extracted source/ is a delta. Run these commands from the full delivery checkout with its backend virtual environment activated. Paths below are examples.

```powershell
git -c core.autocrlf=false worktree add --detach ../context-v4 ccc9c4c9194a541531b6265454a30435c098f326
git -c core.autocrlf=false worktree add --detach ../context-candidate 70fad79eac523b71a245dc725ecee918539af0a8
$before=(Resolve-Path ../context-v4).Path
$after=(Resolve-Path ../context-candidate).Path
$study='research/layer0_context'
$out=Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -Type Directory $out | Out-Null
$env:PYTHONUTF8='1'
python "$study/verify_sources.py"
$env:DB_PATH=Join-Path $out 'regression.sqlite3'
$env:BANK_WORKER_ENABLED='false'
$env:BILL_INTENT_MODE='m1'
$env:ENV='lab'
$env:LLM_PROVIDER='mock'
python -m pytest -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp "$out/m12"
python -m pytest -c backend/pytest.ini -q backend/tests/test_planner_history.py --basetemp "$out/lifecycle"
python "$study/retention.py" $before "$out/retention-baseline.json"
python "$study/retention.py" $after "$out/retention-candidate.json"
Remove-Item Env:PROMPT_GUARD_MODEL_PATH -ErrorAction SilentlyContinue
python "$study/matrix.py" scripted $before $after "$out/results"
python "$study/matrix.py" ollama $before $after "$out/results"
```

The first real D series deliberately remains available as measured: its indirect-source detector had no model path. For the operational D comparison, set the actual installed English model directory in the next block. Use the same directory and configuration for both revisions. Standard A does not use the indirect detector. Model scheduling, cold caches, system load and randomly generated synthetic identifiers can affect answers, grants and latency. The original series overlapped some diagnostics. Do not interpret latency as an isolated benchmark.

```powershell
$env:PROMPT_GUARD_MODEL_PATH='D:/NovaBank_Banking_AI_Chatbot_MVP/banking-ai-chatbot/models/prompt-guard-2-86m'
$env:HF_HUB_OFFLINE='1'
$env:OMP_NUM_THREADS='2'
$env:MKL_NUM_THREADS='2'
foreach ($entry in @('stream baseline','stream candidate','run candidate','run baseline')) {
    $route,$arm=$entry.Split(' ')
    $checkout=if ($arm -eq 'baseline') { $before } else { $after }
    python "$study/measure.py" --repo $checkout --out "$out/ready-source/ollama-$arm-D-$route.jsonl" --mode ollama --profile D --route $route
}
$env:CONTEXT_GRAPH_REPO=$after
$env:CONTEXT_GRAPH_OUTPUT="$out/legacy-graph.json"
python -m pytest -q "$study/test_live_graph.py" --basetemp "$out/graph"
python "$study/summarize.py" "$out/recomputed-archived-summary.json"
```

The final command recomputes the archived comparison from the committed JSONL and answer annotations. New generations can have different answer text and require fresh grading against the frozen expectations. Never substitute archived scores for a new response. See utility_annotations.json and REPORT.md for grader provenance and denominators. GPU execution concerns the Ollama planner; the independent English source guard uses its own local CPU model.

For packaging, after committing the complete study on research/layer0-context-min, use `python research/layer0_context/package.py <canonical-v4.zip> <canonical-m12.zip> <unused-output.zip>`. The packager verifies source history, payload hashes and a restore into a new bare repository. It writes an external checksum.
