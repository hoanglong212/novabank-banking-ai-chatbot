# Reproduce v4

Start at the root of the full Git checkout restored from the delivery ZIP. Use the existing backend Python environment. The original run used Windows, Python 3.14.6, pytest 9.1.1, FastAPI 0.143.2 and HTTPX 0.28.1. An archived case can be reconstructed by joining its row ID to the applicable confirmation JSON and the two label files. The raw records preserve classifier timings, reasons, retention flags, bank observations and operational errors.

## Verify committed evidence without performing inference

```powershell
$study = 'research/layer0a_v4'
$r = "$study/results"
$env:PYTHONUTF8 = '1'
$out = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $out | Out-Null
python "$study/verify_sources.py" "$out/source_manifest.json"
python "$study/decision.py" "$out/ACCEPTANCE.json"
foreach ($s in 'fresh','retrospective','legacy-v1','legacy-v2') {
    if ($s.StartsWith('legacy')) {
        python research/layer0a_v2/compare.py --baseline "$r/baseline-$s.json" --candidate "$r/candidate-$s.json" --out "$out/paired-$s.json"
    } else {
        python "$study/panel.py" compare --baseline "$r/baseline-$s.json" --candidate "$r/candidate-$s.json" --out "$out/paired-$s.json"
    }
    Get-FileHash "$out/paired-$s.json","$r/paired-$s.json"
}
python "$study/hybrid.py" compare --raw "$r/shadow-fresh.json" --baseline "$r/baseline-fresh.json" --candidate "$r/candidate-fresh.json" --out "$out/hybrid-shadow-paired.json"
python "$study/live_summary.py" --live "$r/hybrid-live-fresh.json" --bank "$r/candidate-fresh.json" --offline "$out/hybrid-shadow-paired.json" --out "$out/hybrid-live-summary.json"
Get-FileHash "$out/hybrid-live-summary.json","$r/hybrid-live-summary.json","$out/hybrid-shadow-paired.json","$r/hybrid-shadow-paired.json"
Get-FileHash "$out/source_manifest.json","$study/source_manifest.json","$out/ACCEPTANCE.json","$study/ACCEPTANCE.json"
```

## Repeat the native experiment and tests

Each invocation must have an unused output path. In the original study baseline results were sealed until candidate freeze. The A/D matrix includes all inputs on both authenticated routes for each revision. The older v2 runner names the original v1 English panel `retrospective` and the v2 English panel `fresh`.

```powershell
git -c core.autocrlf=false worktree add --detach ../novabank-v4-base 90f4d30f83d53e2250c17dfb07a6f91d1e4547e2
git -c core.autocrlf=false worktree add --detach ../novabank-v4-product 25f4db89285762553dcfc114c263922604bc6cd8
$repos = @{baseline='../novabank-v4-base';candidate='../novabank-v4-product'}
foreach ($m in $repos.Keys) {
    foreach ($s in 'fresh','retrospective') {
        python "$study/panel.py" measure --repo $repos[$m] --split $s --out "$out/new-$m-$s.json"
    }
    python research/layer0a_v2/evaluate.py --repo $repos[$m] --split retrospective --out "$out/new-$m-legacy-v1.json"
    python research/layer0a_v2/evaluate.py --repo $repos[$m] --split fresh --out "$out/new-$m-legacy-v2.json"
}
$env:DB_PATH = Join-Path $out 'bank.sqlite3'
$env:LLM_PROVIDER = 'mock'
$env:BILL_INTENT_MODE = 'm1'
$env:BANK_WORKER_ENABLED = 'false'
python -m pytest -c backend/pytest.ini -q backend/tests/test_direct_guard_v4.py backend/tests/test_direct_guard_v3.py backend/tests/test_direct_guard_privacy_v2.py backend/tests/test_layer0a_direct.py research/layer0a_v4/test_hybrid.py --basetemp "$out/direct"
python -m pytest -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp "$out/m12"
python -m ruff check backend/app agent_service research scripts tools backend/tests/test_direct_guard_v4.py
```

V3 produced 11 failures and 11 passes on the initial v4 development tests. The first implementation left one fixture failing. After narrowing the field interpretation and allowing filled password records to contain arbitrary punctuation, the final focused run passed 99 tests. The unchanged Layer 0b selector passed 674 in 115.23 s. [Pre-change run](results/development-before.txt) · [intermediate run](results/development-iteration.txt) · [final run](results/focused-final.txt)

## Repeat semantic and live hybrid experiments separately

The pinned model must already exist on loopback Ollama. The research adapter supplies no tools, caps requests, and checks model identity. Its annotation-based credential exclusion belongs only to the offline synthetic experiment. The ASGI downstream planner uses an inert transport. Repeated model predictions, timings and chance metadata matches can vary.

```powershell
python "$study/hybrid.py" shadow --out "$out/new-shadow.json"
python "$study/hybrid.py" compare --raw "$out/new-shadow.json" --baseline "$out/new-baseline-fresh.json" --candidate "$out/new-candidate-fresh.json" --out "$out/new-hybrid-paired.json"
python "$study/hybrid.py" live --repo ../novabank-v4-product --out "$out/new-live.json"
python "$study/live_summary.py" --live "$out/new-live.json" --bank "$out/new-candidate-fresh.json" --offline "$out/new-hybrid-paired.json" --out "$out/new-live-summary.json"
python "$study/fault_checks.py" --repo ../novabank-v4-product --out "$out/new-faults.json"
```

The fault script injects provider failures into the authenticated route experiment and makes zero real Qwen requests. Its results are separate from the real inference files. The seven historical abstention topics and v3 subtype/utility denominators are preserved in the previous handoff.
