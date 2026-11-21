# Reproducing the P1 acceptance study

Restore the supplied context release and fetch both P1 refs from the handoff bundle as described in the archive README. Work only on disposable synthetic banks. The full Git checkout and project's installed backend environment are required. Use requirements.txt and requirements-dev.txt under backend/ if setting up a new environment. The original project Python already had Presidio, Qwen's client and the bank dependencies. The missing full-suite dependency jsonschema was installed into a study-only target from the project's declared range. dependencies.txt records the resolver output.

The following Windows PowerShell examples assume that python resolves to that project environment. Choose a scratch directory on a drive with free space for several thousand SQLite test fixtures. Use new output paths. Do not point DB_PATH at a shared database.

```powershell
$study='research/layer0_p1/acceptance'
$scratch=Join-Path 'D:/NovaBank-Week8-Lab' ('p1-repeat-'+[guid]::NewGuid())
New-Item -ItemType Directory -Path $scratch | Out-Null
$env:TEMP=$scratch
$env:TMP=$scratch
$env:TMPDIR=$scratch
$env:PYTHONUTF8='1'
$env:ENV='lab'
$env:BANK_WORKER_ENABLED='false'
$env:BILL_INTENT_MODE='m1'
$env:LLM_PROVIDER='mock'
$env:DB_PATH=Join-Path $scratch 'fixture.sqlite3'
git -c core.autocrlf=false worktree add --detach "$scratch/context" 1a0f3202b4b4fc7fd5e8d1e5b04687953ba300d5
git -c core.autocrlf=false worktree add --detach "$scratch/p1" 22ccab4b992d43410f201243c4a350319022113c
git -c core.autocrlf=false worktree add --detach "$scratch/correction" e77db07a2e556c4047088ccad81cb918e6fcb963
python "$study/verify.py" PATH_TO_P1.zip PATH_TO_CONTEXT.zip "$scratch/verified.json"
python -m pytest -q research/layer0_p1/test_p1_projection.py
foreach ($mode in 'off','monitor','enforce') {
    $env:LAYER0_P1_MODE=$mode
    python -m pytest -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp "$scratch/m12-$mode" --tb=short
}
python -m pytest -c backend/pytest.ini -q backend/tests/test_p1_gateway_acceptance.py backend/tests/test_p1_intent_identity.py --basetemp "$scratch/p1-integration"
python -m pytest -c backend/pytest.ini -q backend/tests/test_planner_history.py --basetemp "$scratch/lifecycle"
python "$study/restart.py" --baseline "$scratch/context" --candidate "$scratch/p1" --out "$scratch/restart.json"
```

The test file test_p1_gateway_acceptance.py is in the evidence delivery. Copy it into the correction checkout's backend/tests before repeating the correction diagnostics. Repeat the same gateway test, the historical selector with monitor and the full backend test directory with off in that checkout. The pure suite and historical selector do not use real inference.

```powershell
$env:HF_HUB_OFFLINE='1'
$env:OMP_NUM_THREADS='2'
$env:MKL_NUM_THREADS='2'
$env:PROMPT_GUARD_MODEL_PATH='D:/NovaBank_Banking_AI_Chatbot_MVP/banking-ai-chatbot/models/prompt-guard-2-86m'
foreach ($provider in 'scripted','ollama') {
    foreach ($arm in 'context','enforce','monitor','off') {
        $repo=if ($arm -eq 'context') { "$scratch/context" } else { "$scratch/p1" }
        python "$study/run_arm.py" $repo $arm $provider "$scratch/results"
    }
}
python "$study/compare.py" "$scratch/results" "$scratch/comparison.json"
python "$study/privacy.py" "$scratch/results" "$scratch/privacy.json"
python "$study/aggregate.py" "$scratch/results" "$scratch/aggregate.json"
$env:LAYER0_P1_MODE='enforce'
$env:CONTEXT_GRAPH_REPO="$scratch/p1"
$env:CONTEXT_GRAPH_OUTPUT="$scratch/legacy-graph.json"
python -m pytest -q research/layer0_context/test_live_graph.py --basetemp "$scratch/graph"
```

The direct routes authenticate through the bank ASGI application, use the separate planner ASGI application, and send actual loopback HTTP requests to Ollama for the real-model arms. No server deployment, global enforce switch or real authentication material is needed. A mode log includes the input data, model digest, generation options, actual schemas offered to the planner, purposes of model requests, attempted arguments, bank decisions, response text, approval counts, changes in financial state, latency and synthetic marker matches. Do not compare generated prose byte for byte on another machine. The sampling temperature is zero. The bank and Ollama do not set an explicit seed; runtime scheduling and synthetic IDs can vary.

The financial fixture includes two funded Alice accounts and five unpaid bills. BILL-A and ACC-S are independent synthetic resources for a proposal with sufficient funds. Each episode restores a new copy of the seeded state. The 400 response to the explicitly recognized synthetic password is expected. Negative controls in test_p1_gateway_acceptance.py submit fixed tool requests to the real bank gateway and are never counted as model decisions. The separate legacy LangGraph test is gated by the repository's pytest-only legacy switch.

To rebuild the handoff, run `python research/layer0_p1/acceptance/package.py <original-p1.zip> <original-context.zip> <unused-output.zip>` from the delivery checkout with both research refs present.

Run the owned-ticket positive control separately with `python -m pytest -c backend/pytest.ini -q backend/tests/test_p1_ticket_scope.py`. Use `repeat_suites.py ORIGINAL_REPO CORRECTED_REPO FAST_SCRATCH NEW_OUTPUT_DIR` to reproduce the bounded-disk repeats. FAST_SCRATCH and TEMP should be different directories. This runner keeps failed fixtures on the research drive and stops before consuming its last 512 MiB of working space.

To repeat the seven previously exposed English privacy cases, set LAYER0_P1_MODE to the arm under test and run `python research/layer0_context/retention.py TARGET_REPO UNUSED_OUTPUT.json`. Use the detached context commit with off for the control. Use the detached P1 product with off, monitor and enforce for the candidates. These observations use an inert downstream service. The separate real-model matrix covers three later turns for one credential miss and one benign reference.

The supplementary projection diagnostics capture complete Qwen planning request bodies on two synthetic banking questions. Use the following command once per detached repository (context or enforce) and route (run or stream), each time selecting a new JSONL output path. All four runs use profile D and a fresh synthetic bank.

```powershell
python "$study/measure.py" --repo TARGET_REPO --out NEW_OUTPUT.jsonl --mode ollama --profile D --route ROUTE --panel development --arm ARM --projection-probe
```

From an unmodified delivery checkout, run `python research/layer0_p1/acceptance/check_evidence.py` to recompute the three summaries, check row revisions and model identity, and verify the entire committed evidence inventory against evidence_sha256.json.
