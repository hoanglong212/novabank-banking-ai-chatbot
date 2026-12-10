# P1.1 baseline verification

Tested revision `c586f9b628e27c2fbc9d43becc68ef2c157ad6a5` on the isolated branch `research/layer0-p11`. Its parent is P1 delivery `a875c6cd0c6c64515c5735d30fe08a9e38663441`. The sole change is the cherry-picked audit registry entry from `e77db07a2e556c4047088ccad81cb918e6fcb963`.

The 674-test M1.2 selector passed in 712.44 seconds with P1 off. It used the existing project Python environment, a fresh disposable database and mock planning. This is software regression evidence. [Full output](m12-off.txt)

```powershell
$env:ENV='lab'
$env:BILL_INTENT_MODE='m1'
$env:LAYER0_P1_MODE='off'
$env:LLM_PROVIDER='mock'
$env:BANK_WORKER_ENABLED='false'
$env:DB_PATH=Join-Path $scratch 'isolated-bank.sqlite3'
python -m pytest -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp "$scratch/pytest"
```

Use a new scratch directory for each run. Source verification covered 176 previous ZIP payloads, 14 distinct manifest paths and all four policy files. The registry's committed Git blob exactly matches the correction. Git checked out that one file with Windows line endings, recorded with its separate on-disk digest. The workspace has no engineering.json. The repository pytest selector is the applicable executable check. [Source hashes](source-verification.json) · [Framework diagnostic](framework.txt)
