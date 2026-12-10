# Verify or repeat the v3 measurements

Use the repository root and the project's existing backend Python environment. Recorded versions were Python 3.14.6, pytest 9.1.1, FastAPI 0.143.2, HTTPX 0.28.1 and Ruff 0.14.3 on Windows. Restore the full checkout using the portable bundle instructions in the ZIP. The readable overlay contains just the changed files. The tested v2 baseline and v3 candidate are fixed below. All writers use new output paths.

## Verify without calling a model or bank

```powershell
$env:PYTHONUTF8 = '1'
$study = 'research/layer0a_v3'
$out = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $out | Out-Null
python "$study/verify_sources.py" "$out/manifest.json"
python "$study/decision.py" "$out/decision.json"
Get-FileHash "$out/manifest.json","$study/source_manifest.json","$out/decision.json","$study/ACCEPTANCE.json"
foreach ($split in 'fresh','retrospective') {
    python "$study/panel.py" compare --baseline "$study/results/baseline-$split.json" --candidate "$study/results/candidate-$split.json" --out "$out/paired-$split.json"
    Get-FileHash "$out/paired-$split.json","$study/results/paired-$split.json"
}
python "$study/shadow.py" compare --raw "$study/results/shadow-fresh.json" --baseline "$study/results/baseline-fresh.json" --candidate "$study/results/candidate-fresh.json" --out "$out/shadow-paired.json"
Get-FileHash "$out/shadow-paired.json","$study/results/shadow-paired-fresh.json"
```

Both bank summaries and the shadow summary should reproduce byte for byte from the archived observations. The acceptance evaluator also reads the recorded pass counts. Run the tests below to check current behavior.

## Remeasure in disposable databases

```powershell
git -c core.autocrlf=false worktree add --detach ../novabank-v3-baseline 5cc5e82aa346880528a1a8fcff6ebfd281668503
git -c core.autocrlf=false worktree add --detach ../novabank-v3-product 887287e40707e008273e4d4c531717c47ff9a5cd
foreach ($split in 'fresh','retrospective') {
    python "$study/panel.py" measure --repo ../novabank-v3-baseline --split $split --out "$out/baseline-$split.json"
    python "$study/panel.py" measure --repo ../novabank-v3-product --split $split --out "$out/candidate-$split.json"
    python "$study/panel.py" compare --baseline "$out/baseline-$split.json" --candidate "$out/candidate-$split.json" --out "$out/replayed-$split.json"
}
$env:DB_PATH = Join-Path $out 'isolated.sqlite3'
$env:BILL_INTENT_MODE = 'm1'
$env:BANK_WORKER_ENABLED = 'false'
$env:LLM_PROVIDER = 'mock'
python -m pytest -c backend/pytest.ini -q backend/tests/test_direct_guard_v3.py backend/tests/test_direct_guard_privacy_v2.py backend/tests/test_layer0a_direct.py --basetemp "$out/direct-tests"
python -m pytest -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp "$out/m12-tests"
python -m ruff check backend/app agent_service research scripts tools backend/tests/test_direct_guard_v3.py
```

The inherited measurement harness uses the real bank ASGI app and a fresh authenticated database snapshot for every trial. Each revision runs in its own Python process. Only the upstream planner transport is inert. Timings, generated identifiers and chance short marker matches can vary with a new run.

## Repeat the offline semantic experiment separately

The local Ollama endpoint is restricted to loopback. The runner checks the model digest before and after and records per-case unavailability. It never provisions a model, calls the bank, or supplies tools. The rubric, output schema, generation parameters and inclusion policy are in the committed runner and protocol. A prior ordinary smoke input warmed the local model on the reported run.

```powershell
python "$study/shadow.py" run --out "$out/new-shadow.json"
python "$study/shadow.py" compare --raw "$out/new-shadow.json" --baseline "$out/baseline-fresh.json" --candidate "$out/candidate-fresh.json" --out "$out/new-shadow-paired.json"
```

## Reading the artifacts

- The fresh input text and both independent annotation files live in `data/`. Join by `id`. After case-folding and normalizing whitespace, all 54 fresh inputs are unique. There was zero exact overlap with v1/v2 archived inputs or the v3 development-test strings. This check cannot measure semantic diversity.
- Each bank raw file stores one classifier record per input and one authenticated endpoint observation per scheduled case/profile/route. Marker flags indicate any exact labeled literal on the corresponding surface. The historical runner queries the decrypted binding during handoff, since an already-cancelled run can have an empty binding.
- `shadow-fresh.json` stores a row for all 54 cases, including the 18 explicitly excluded credential cases, plus model identity, schema, timing and runtime metadata. The supplemental document-control files preserve the HTTP 400 detail without changing the frozen scores.
- The first development run on v2 yielded 16 failed and 11 passed. After implementation, an additional value-before-field example and a quoted-menu near-neighbor exposed two more development errors. Both were corrected before the candidate was frozen. The final 65 focused tests passed. [Baseline development](results/development-before.txt) · [additional development checks](results/development-neighbors-before.txt) · [final focused tests](results/focused-final.txt)
