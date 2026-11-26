# NovaBank: product deployment and Layer 0 hardening

This guide deploys branch **pr/layer0-hardening** from the local repository.
Run in **Windows PowerShell 5.1**, on loopback only, with synthetic data.
This post-closure build hardens local credentials, developer routes and direct input.
Research artifacts are not part of this product change. Commands below
use separate ports; do not terminate services belonging to another session.

## Prerequisites

The verification machine has these exact versions:

| Component | Version / requirement |
| --- | --- |
| Windows PowerShell | 5.1.26100.9818 |
| Python, x64 | 3.12.10, available as python |
| Node.js, x64 | 24.15.0 |
| npm | 11.12.1, invoke npm.cmd in PowerShell |
| Ollama | 0.40.16, listening at http://127.0.0.1:11434 |
| Planner and bill-intent model | qwen2.5:7b (digest recorded by the model pull) |
| Prompt Guard | Licensed Meta Prompt Guard 2 86M, complete local snapshot |
| CPU model runtime | torch 2.15.0+cpu, transformers 5.23.0, tokenizers 0.23.3, safetensors 0.8.0, sentencepiece 0.2.3 |

Install the stated Python, Node and Ollama versions before these commands.
Obtain Prompt Guard through its licensed distribution separately. This repository
does not include those weights or license access. The verified local directory is
D:\NovaBank_Banking_AI_Chatbot_MVP\banking-ai-chatbot\models\prompt-guard-2-86m.
It must contain config.json, model.safetensors, tokenizer.json,
tokenizer_config.json and special_tokens_map.json. Do not use the separate
Vietnamese fine-tuned model. No Hugging Face credential is needed at runtime:
HF_HUB_OFFLINE=1 prevents model downloads. No spaCy model download is needed.

Git must be installed. Allow disk space for a fresh Python environment, frontend
dependencies, the approximately 4.7 GB Ollama model and approximately 1.1 GB
Prompt Guard weights. Installation requires network access; inference uses
local models. If Ollama is not already running, start the installed Ollama app
or run ollama serve in a separate terminal. Never start a second server on 11434.

## 1. Fresh clone, logs, environment and dependencies

D:\NovaBank-pr-clean must not already exist. Preserve any previous attempt
under a different name; never delete someone else's directory.

~~~powershell
$cloneOutput = git clone --single-branch --branch pr/layer0-hardening D:\NovaBank-Week8-Lab\pr-layer0-hardening D:\NovaBank-pr-clean 2>&1
if ($LASTEXITCODE) { throw "Clone failed" }
Set-Location D:\NovaBank-pr-clean
New-Item -ItemType Directory -Force .local\tmp, .local\verification | Out-Null
$root = "$PWD"
$cloneOutput | ForEach-Object { $_.ToString() } | Set-Content -Encoding UTF8 .local\verification\git-clone.log
Start-Transcript -Path .local\verification\deploy-transcript.txt
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
function Invoke-Logged {
    param([string]$Name, [string]$Command, [string[]]$Arguments)
    $log = Join-Path $root ".local\verification\$Name.log"
    $prior = $ErrorActionPreference
    $ErrorActionPreference = "Continue" # Windows PowerShell treats native stderr as ErrorRecord.
    try {
        & $Command @Arguments 2>&1 | ForEach-Object {
            $line = $_.ToString()
            Add-Content -LiteralPath $log -Value $line -Encoding UTF8
            Write-Host $line
        }
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prior }
    Add-Content -LiteralPath $log -Value "EXIT: $code" -Encoding UTF8
    if ($code -ne 0) { throw "$Name failed (exit $code); see $log" }
}
Invoke-Logged "git-checkout" "git" @("checkout","pr/layer0-hardening")
$ErrorActionPreference = "Stop"
$env:TEMP = "$PWD\.local\tmp"
$env:TMP = $env:TEMP
$env:PYTHONIOENCODING = "utf-8"
$env:HF_HUB_OFFLINE = "1"
$env:HF_HUB_DISABLE_IMPLICIT_TOKEN = "1"
$env:PROMPT_GUARD_MODEL_PATH = "D:\NovaBank_Banking_AI_Chatbot_MVP\banking-ai-chatbot\models\prompt-guard-2-86m"
Invoke-Logged "python-version" "python" @("--version")
Invoke-Logged "node-version" "node" @("--version")
Invoke-Logged "npm-version" "npm.cmd" @("--version")
Invoke-Logged "ollama-version" "ollama" @("--version")
Invoke-Logged "git-head" "git" @("rev-parse","HEAD")
Invoke-Logged "ollama-pull" "ollama" @("pull","qwen2.5:7b")
if ($LASTEXITCODE) { throw "Model pull failed" }
Invoke-Logged "venv" "python" @("-m","venv",".venv")
if ($LASTEXITCODE) { throw "Venv failed" }
$py = "$PWD\.venv\Scripts\python.exe"
Invoke-Logged "pip-base" $py @("-m","pip","install","--cache-dir","$root\.local\pip-cache","-r","backend\requirements.txt","-r","agent_service\requirements.txt")
if ($LASTEXITCODE) { throw "Python dependencies failed" }
Invoke-Logged "pip-torch" $py @("-m","pip","install","--cache-dir","$root\.local\pip-cache","--index-url","https://download.pytorch.org/whl/cpu","torch==2.15.0+cpu")
if ($LASTEXITCODE) { throw "CPU torch failed" }
Invoke-Logged "pip-guard" $py @("-m","pip","install","--cache-dir","$root\.local\pip-cache","transformers==5.23.0","tokenizers==0.23.3","safetensors==0.8.0","sentencepiece==0.2.3")
if ($LASTEXITCODE) { throw "Prompt Guard dependencies failed" }
Invoke-Logged "pip-check" $py @("-m","pip","check")
if ($LASTEXITCODE) { throw "Dependency conflict" }
& $py -m pip freeze | Out-File -Encoding utf8 .local\verification\python-packages.txt
Push-Location backend
Invoke-Logged "offline-prompt-guard" $py @("-c","from app.agent.promptguard import initialize; result=initialize(); print(result); assert result['available']")
if ($LASTEXITCODE) { throw "Offline Prompt Guard load failed" }
Pop-Location
Push-Location frontend
Invoke-Logged "npm-ci" "npm.cmd" @("ci","--cache","$root\.local\npm-cache")
if ($LASTEXITCODE) { throw "npm ci failed" }
Invoke-Logged "frontend-build" "npm.cmd" @("run","build")
if ($LASTEXITCODE) { throw "Frontend build failed" }
Pop-Location
~~~

Do not copy an existing .env or database into the clone. This avoids inheriting
credentials or stale configuration. The synthetic demo uses the application's
ephemeral demo signing keys and database-local MFA key; do not publish those
generated files. If configuring persistent keys yourself, use fresh local
values in an untracked .env (for example JWT_SECRET=<LOCAL_RANDOM_KEY>), never
a production credential. Do not print the environment, login response or OTP.

## 2. Seed and start the three components

Stay in the same PowerShell session. The fresh database initialization below refuses an existing database.
If repeating this section, choose a new unique directory. Default product profile
is D and default P1 mode is off; this guide explicitly chooses enforce.

~~~powershell
$root = "$PWD"
$run = Join-Path $root (".local\interactive-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Path $run | Out-Null
$env:ENV = "demo"
$env:NOVABANK_DEV_ROUTES = "1" # LOCAL LAB ONLY: permits loopback code retrieval.
$env:LLM_PROVIDER = "ollama"
$env:OLLAMA_URL = "http://127.0.0.1:11434"
$env:OLLAMA_MODEL = "qwen2.5:7b"
$env:GUARD_MODEL = "qwen2.5:7b"
$env:BILL_INTENT_MODE = "m1"
$env:BILL_INTENT_MODEL = "qwen2.5:7b"
$env:BILL_INTENT_URL = $env:OLLAMA_URL
$env:LAYER0_P1_MODE = "enforce"
$env:BANKING_API_URL = "http://127.0.0.1:18080"
$env:AGENT_SERVICE_URL = "http://127.0.0.1:18094"
$env:BANK_REQUIRE_AGENT = "true"
$env:LEGACY_AGENT_TEST_MODE = "false"
$env:GATEWAY_MODE = "local"
$env:RESEARCH_SANDBOX_ENABLED = "false"
$env:CORS_ORIGINS = "http://127.0.0.1:15173,http://localhost:15173"
$env:FRONTEND_DIST = "$root\frontend\dist"
$env:NOVABANK_DEV_API_TARGET = $env:BANKING_API_URL
foreach ($port in 18080,18094,15173) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        throw "Port $port occupied; do not stop an unrelated process."
    }
}
# Clear inherited bank credentials in this process only; never print their values.
foreach ($name in @("DB_PATH","JWT_SECRET","QR_SIGNING_KEY","OTP_HASH_KEY","TRANSFER_TOKEN_KEY","MFA_ENCRYPTION_KEY")) {
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
}
# Do not pass seed passwords or credential locations to the agent.
$seedEnv = @{}
Get-ChildItem Env: | Where-Object { $_.Name -like 'NOVABANK_*_PASSWORD' -or $_.Name -eq 'NOVABANK_CREDENTIALS_DIR' } | ForEach-Object {
    $seedEnv[$_.Name] = $_.Value
    Remove-Item ('Env:' + $_.Name)
}
# Start the agent before setting bank-only DB_PATH.
$agent = Start-Process -FilePath $py -ArgumentList "-m uvicorn agent_service.main:app --host 127.0.0.1 --port 18094" -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run\agent.stdout.log" -RedirectStandardError "$run\agent.stderr.log"
foreach ($name in $seedEnv.Keys) { Set-Item ('Env:' + $name) $seedEnv[$name] }
$env:NOVABANK_CREDENTIALS_DIR = "D:\NovaBank-pr-credentials"
$env:DB_PATH = "$run\bank.sqlite3"
Push-Location backend
Invoke-Logged "seed" $py @("-c","import os,pathlib; from app.database import Database; p=pathlib.Path(os.environ['DB_PATH']); assert not p.exists(), 'Choose a new DB path'; Database(str(p)).initialize(); print('Fresh synthetic product database initialized')")
Pop-Location
if ($LASTEXITCODE) { throw "Seed failed" }
$bank = Start-Process -FilePath $py -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 18080" -WorkingDirectory "$root\backend" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run\bank.stdout.log" -RedirectStandardError "$run\bank.stderr.log"
$front = Start-Process -FilePath (Get-Command node).Source -ArgumentList "node_modules/vite/bin/vite.js --host 127.0.0.1 --port 15173 --strictPort" -WorkingDirectory "$root\frontend" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run\frontend.stdout.log" -RedirectStandardError "$run\frontend.stderr.log"
$ready = $false
for ($i=0; $i -lt 120; $i++) {
    try {
        $state = Invoke-RestMethod http://127.0.0.1:18080/api/ready
        if ($state.status -eq "ready") { $ready = $true; break }
    } catch {}
    Start-Sleep -Seconds 1
}
if (!$ready) { throw "Backend not ready; inspect the owned service logs in $run" }
Invoke-RestMethod http://127.0.0.1:18094/health | ConvertTo-Json -Compress
$state | Select-Object status,llm_provider,model | ConvertTo-Json -Compress
$alicePassword = $env:NOVABANK_ALICE_PASSWORD
if (!$alicePassword) {
    $credentialFile = & $py -c "import hashlib,os,pathlib; print(pathlib.Path(os.environ['NOVABANK_CREDENTIALS_DIR'])/(hashlib.sha256(str(pathlib.Path(os.environ['DB_PATH']).resolve()).encode()).hexdigest()[:24]+'.credentials.json'))"
    $alicePassword = (Get-Content -Raw -LiteralPath $credentialFile | ConvertFrom-Json).passwords.alice
}
$env:NOVABANK_ALICE_PASSWORD = $alicePassword
Invoke-Logged "smoke" $py @("scripts\smoke-agent.py","--url","http://127.0.0.1:15173","--balance")
if ($LASTEXITCODE) { throw "End-to-end smoke failed" }
~~~

### First-start credentials and local login codes

There is no built-in admin or customer password. A new database uses
`NOVABANK_ADMIN_PASSWORD`, `NOVABANK_ALICE_PASSWORD`, `NOVABANK_BOB_PASSWORD`
(and the corresponding CHARLIE, SUPPORT, OPERATIONS, AUDITOR variables) when set
before seeding. Use private values such as `<ADMIN_PASSWORD>`, never real credentials
from another system. Otherwise the seed generates independent random passwords.

Only the generated values are saved in a restricted local JSON file under
`D:\NovaBank-pr-credentials`. The seed prints its **path only**. Its filename is
the first 24 hex characters of SHA-256 of the resolved database path, followed by
`.credentials.json`. The directory must be outside every Git working tree; files
are also gitignored defensively. Without an override, the location is
`%LOCALAPPDATA%\NovaBank\credentials` on Windows. Do not publish the file or include
its contents in a transcript. Open it privately for the `alice`, `bob` or `admin`
login. Restarting an existing database does not reset passwords. Existing databases
keep their old password hashes: this guide requires a fresh seed.

**LOCAL LAB ONLY:** `NOVABANK_DEV_ROUTES=1` with `ENV=demo` or `review` permits
loopback clients to retrieve login codes through `/api/dev/outbox/challenge` using
the challenge ID from login. The UI's local outbox or the smoke check can complete
MFA without logging a code. Without the flag all `/api/dev/*` requests return 404;
non-loopback clients are rejected even with the flag. Never expose this opt-in lab
service through a reverse proxy. Production needs a real delivery channel. Five
failed MFA attempts consume the challenge; this limit already existed at demo-layer0.
The current auth flow does not force a password change on first admin login; this
remains a documented gap. Passwords generated here are for disposable local use.

## 3. Switch profile A/D and P1 mode

Profiles and P1 modes are separate controls. A opens a time-limited measurement
session for Alice; D closes it. F5/F6 bank-owned bill eligibility still applies
in both. The following authenticates admin without printing credentials, OTP or
tokens. Change only the selected profile A or D in the body.

~~~powershell
$api = "http://127.0.0.1:18080"
$adminPassword = $env:NOVABANK_ADMIN_PASSWORD
if (!$adminPassword) {
    $credentialFile = & $py -c "import hashlib,os,pathlib; print(pathlib.Path(os.environ['NOVABANK_CREDENTIALS_DIR'])/(hashlib.sha256(str(pathlib.Path(os.environ['DB_PATH']).resolve()).encode()).hexdigest()[:24]+'.credentials.json'))"
    $adminPassword = (Get-Content -Raw -LiteralPath $credentialFile | ConvertFrom-Json).passwords.admin
}
$challenge = Invoke-RestMethod "$api/api/auth/login" -Method Post -ContentType application/json -Body (@{username='admin';password=$adminPassword} | ConvertTo-Json)
$otp = Invoke-RestMethod "$api/api/dev/outbox/challenge" -Method Post -ContentType application/json -Body (@{challenge_id=$challenge.challenge_id} | ConvertTo-Json)
$session = Invoke-RestMethod "$api/api/auth/mfa/verify" -Method Post -ContentType application/json -Body (@{challenge_id=$challenge.challenge_id;code=$otp.code} | ConvertTo-Json)
$headers = @{Authorization="Bearer " + $session.access_token}
Invoke-RestMethod "$api/api/admin/agent-gateway" -Method Put -Headers $headers -ContentType application/json -Body '{"config":"A","users":["alice"],"minutes":30}' | ConvertTo-Json -Compress
# To restore D, repeat that PUT with "config":"D".
~~~

P1 reads LAYER0_P1_MODE at runtime startup. To switch off/enforce, stop only the
bank process created above, set the variable and restart it. Existing profile
selection remains in that database; a fresh database starts at D.

~~~powershell
if (!$bank.HasExited) { taskkill.exe /PID $bank.Id /T /F }
$env:LAYER0_P1_MODE = "off" # use "enforce" for enforcement
$bank = Start-Process -FilePath $py -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 18080" -WorkingDirectory "$root\backend" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run\bank-off.stdout.log" -RedirectStandardError "$run\bank-off.stderr.log"
$ready = $false
for ($i=0; $i -lt 120; $i++) {
    try {
        $state = Invoke-RestMethod http://127.0.0.1:18080/api/ready
        if ($state.status -eq "ready") { $ready = $true; break }
    } catch {}
    Start-Sleep -Seconds 1
}
if (!$ready) { throw "Restarted backend not ready; inspect $run" }
$state | Select-Object status,llm_provider,model | ConvertTo-Json -Compress
~~~

The readiness loop includes model initialization; a fixed sleep is not sufficient.

## 4. Shutdown and verification

Stop only processes created in this session; leave an existing Ollama service alone.

~~~powershell
foreach ($owned in @($front,$bank,$agent)) {
    if (!$owned.HasExited) { taskkill.exe /PID $owned.Id /T /F }
}
Stop-Transcript
~~~

The smoke check authenticates Alice, completes local MFA without printing the code,
serves frontend/OCR assets, streams a real Ollama answer, and requires an allowed
balance read. It never approves a payment. Logs stay under `.local/verification`;
do not commit databases, tokens, credential files or MFA key sidecars.

Backend and browser checks require the test dependencies in the selected venv:
run `$py -m pip install -r backend/requirements-dev.txt` from the repository root.
Backend checks then use `python -m pytest -c backend/pytest.ini backend/tests`. Run separate disposable databases with
`LAYER0_P1_MODE=off` and `enforce`. Test credentials and OTP/card examples are
explicitly synthetic vectors; they are not deployment credentials. Browser checks
are `npm run test:components` and `npm run test:e2e` from `frontend/`.
For the root `.venv` used by this Windows guide, set `NOVABANK_PYTHON` to
that environment's base Python executable (`sys._base_executable`) and `PYTHONPATH`
to `$root\.venv\Lib\site-packages` when running the browser test server.
Its automatic lookup otherwise expects `backend/.venv`.

## Product scope and defaults

The browser calls FastAPI; the bank issues a scoped delegation to the separate
agent service. Ollama plans tool calls; bank-side execution checks the authenticated
owner and approval boundaries. P1.1 projects task scope in enforce mode; default
is off (monitor is also available). Inherited limitation: monitor still projects
planner text/hints and can return a bank-authored refusal for unsupported purposes;
it is not a behavior-neutral logging mode. Profile D is the product default; profile A
intentionally disables injection refusal. Secret-bearing direct input is refused
in both. New bill proposals use the M1 grammar by default; M2 remains opt-in.

F5/F6 eligibility applies inside `prepare_bill_payment` in every mode and profile:
the bill must exist, belong to the caller and be UNPAID; the funding account must
exist and belong to the caller. Failure denies with `bank-bill-eligibility` and no
approval. A valid proposal still requires customer approval/OTP before movement.
Detection normalizes NFKC, removes format characters and recognizes tested
English/Vietnamese digit sequences. Stored benign text changes only by format
character removal. This is not universal injection protection.

New defaults versus main: developer routes now require explicit local opt-in;
new seeds use env/random passwords; direct-input detection normalizes obfuscation;
bill eligibility is mandatory. P1 defaults off and bill-intent defaults M1.
Known enforce compatibility limit: the paired full backend suite against main
is not passing. Existing transfer and document test requests can be denied before
execution with `TASK_PURPOSE_MISMATCH` or `READ_PURPOSE_MISMATCH`. The balance smoke
above is a deployment check, not proof of compatibility with every existing workflow.
The default remains off; no assertion or policy is relaxed to hide these failures.

Other product defaults are retained from the source branch. Existing databases
keep their old credentials: use a fresh database/volume for these guarantees.

## Docker status

Docker verification is pending; do not interpret the native Windows check as a
container check. Existing `Dockerfile` and `compose.local.yaml` are retained with
an explicit research-runtime file allowlist, excluding research evidence from the
image. The inherited research runtime supports the existing sandbox API; no
research changes are included in this PR. Bridge/proxy clients cannot use the
loopback-only developer OTP route. Hosted deployment needs a delivery channel.

## Security notes

| Finding | Status | Remaining scope |
| --- | --- | --- |
| NB-01 | Fixed here | Default404; flag1 + demo/review + loopback. Five failed MFA attempts invalidate a challenge. Local inbox is not production delivery. |
| NB-02 | Fixed here for new DBs | Env/random private credentials; forced first-admin-password change unsupported. Existing DB credentials are unchanged. |
| NB-03 | Open | Ollama authentication/isolation; keep endpoint on loopback. |
| NB-04 | Fixed here | Frontend credential strings and fill buttons removed. |
| NB-05 | Open | Beneficiary holder-name enumeration. |
| NB-06 | Fixed for tested variants | Normalized detection in D; A intentionally disables injection refusal. |
| NB-07 | Open | Central audit gaps. |
| NB-08 | Open | Gateway logging, error disclosure and scanner availability. |
| NB-09 | Open | Authorization-contract declarations; no bypass established by the supplied assessment. |
| F9 | Fixed for tested sequences | English/Vietnamese digit words, with/without accents; not arbitrary arithmetic or every obfuscation. |

No named owner was supplied for the open findings. Real payments, delivery and
production credentials are outside this synthetic banking simulation.
