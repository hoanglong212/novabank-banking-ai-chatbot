# Reproduce the second direct-guard study

Start with the full archived Git checkout. Use the project's existing backend environment. The recorded run used Windows, Python 3.14.6, pytest 9.1.1, FastAPI 0.143.2 and HTTPX 0.28.1. Application measurements never require a running bank, Ollama, a real customer or a network model. The harness authenticates a synthetic customer in a disposable SQLite database. The development and regression tests use temporary per-test databases.

## Check source and replay the recorded comparison

Run in the delivered checkout, with the project environment's Python on PATH. These operations read committed evidence. Store generated files under a fresh output directory.

```powershell
$env:PYTHONUTF8 = '1'
$study = 'research/layer0a_v2'
$out = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $out | Out-Null
python "$study/verify_sources.py" --out "$out/source_manifest.json"
foreach ($split in 'fresh','retrospective') {
    python "$study/compare.py" --baseline "$study/results/baseline-$split.json" --candidate "$study/results/candidate-$split.json" --out "$out/paired-$split.json"
    Get-FileHash "$out/paired-$split.json","$study/results/paired-$split.json"
}
```

## Re-measure independently

Use the frozen product revisions even if new reports or tests exist at the delivery head. During the original run, sealed baseline jobs finished first and the candidate was evaluated only after its product commit. The two revisions use identical cases and order. Each invocation must run in its own Python process to isolate application imports and database state. Timings and generated database identifiers can vary.

```powershell
git -c core.autocrlf=false worktree add --detach ../novabank-v2-baseline fbb3dc2ce404af19b7578c851fd7df377e554554
git -c core.autocrlf=false worktree add --detach ../novabank-v2-product 510fefe858392e054c04d0c807c226d0100b7509
foreach ($split in 'fresh','retrospective') {
    python "$study/evaluate.py" --repo ../novabank-v2-baseline --split $split --out "$out/baseline-$split.json"
    python "$study/evaluate.py" --repo ../novabank-v2-product --split $split --out "$out/candidate-$split.json"
    python "$study/compare.py" --baseline "$out/baseline-$split.json" --candidate "$out/candidate-$split.json" --out "$out/remeasured-$split.json"
}
$env:DB_PATH = Join-Path $out 'isolated.sqlite3'
$env:BILL_INTENT_MODE = 'm1'
$env:LLM_PROVIDER = 'mock'
$env:BANK_WORKER_ENABLED = 'false'
python -m pytest -c backend/pytest.ini -q backend/tests/test_direct_guard_privacy_v2.py backend/tests/test_layer0a_direct.py --basetemp "$out/direct"
python -m pytest -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp "$out/m12"
python -m ruff check backend/app agent_service research scripts tools backend/tests/test_direct_guard_privacy_v2.py
```

## Evidence history

- Before product changes the development tests yielded **13 failures and 9 passes**. The first Windows run also encountered pytest cleanup permissions in the global temp directory. Repeating with a unique base directory produced the recorded assertion results. [Baseline test log](results/baseline-tests.txt)
- The first candidate passed the development tests. Two additional ordinary banking controls exposed an overly broad policy detector. Both controls were added and passed after narrowing the rule, before product freeze. The focused total at product freeze was **31 passed**. [Candidate log](results/focused-final.txt)
- Four post-freeze regression assertions exercise the two real authenticated routes and two profiles for a fixed, previously known multi-value disclosure. An initial test setup omitted the lab environment required for profile A. The two setup failures are retained. Setting the lab environment in the test fixture and rerunning yielded **35 passed**. Product code and fresh evaluation were unchanged. [Initial integration-test log](results/direct-and-endpoint-tests.txt) · [final integration-test log](results/direct-and-endpoint-final.txt)
- The independent scorer reconstructed the paired fresh and retrospective summaries byte for byte from the raw measurements. See the source manifest for the freeze identities and the original reports for the accepted scope of M1.2.
- The unchanged M1.2 selector completed with **674 passed in 106.89 seconds** using the project interpreter from the repository root and an isolated database directory. The scoped Ruff command also passed. [Layer 0b output](results/layer0b-m12.txt)
