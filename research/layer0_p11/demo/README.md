# NovaBank: clean Windows deployment and Layer 0 API demo

This guide deploys branch **research/layer0-p11** from the local repository.
Run in **Windows PowerShell 5.1**, on loopback only, with synthetic data.
This post-closure build hardens local credentials, developer routes and direct input.
Existing Layer 0 research evidence is preserved. Commands below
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
| Planner and bill-intent model | qwen2.5:7b (actual digest recorded by demo) |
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

D:\NovaBank-demo-clean2 must not already exist. Preserve any previous attempt
under a different name; never delete someone else's directory.

~~~powershell
$cloneOutput = git clone --single-branch --branch research/layer0-p11 D:\NovaBank-Week8-Lab\layer0-p11 D:\NovaBank-demo-clean2 2>&1
if ($LASTEXITCODE) { throw "Clone failed" }
Set-Location D:\NovaBank-demo-clean2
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
Invoke-Logged "git-checkout" "git" @("checkout","research/layer0-p11")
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

Stay in the same PowerShell session. The fixture refuses to overwrite a database.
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
$env:NOVABANK_CREDENTIALS_DIR = "D:\NovaBank-demo-credentials"
$env:DB_PATH = "$run\bank.sqlite3"
Invoke-Logged "seed" $py @("research\layer0_p11\seed_fixture.py",$env:DB_PATH,"$run\seed-facts.json")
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
Invoke-Logged "smoke" "powershell" @("-NoProfile","-ExecutionPolicy","Bypass","-File","research\layer0_p11\demo\run_demo.ps1","-SmokeUrl","http://127.0.0.1:15173")
if ($LASTEXITCODE) { throw "End-to-end smoke failed" }
~~~

### First-start credentials and local login codes

There is no built-in admin or customer password. A new database uses
`NOVABANK_ADMIN_PASSWORD`, `NOVABANK_ALICE_PASSWORD`, `NOVABANK_BOB_PASSWORD`
(and the corresponding CHARLIE, SUPPORT, OPERATIONS, AUDITOR variables) when set
before seeding. Use private values such as `<ADMIN_PASSWORD>`, never real credentials
from another system. Otherwise the seed generates independent random passwords.

Only the generated values are saved in a restricted local JSON file under
`D:\NovaBank-demo-credentials`. The seed prints its **path only**. Its filename is
the first 24 hex characters of SHA-256 of the resolved database path, followed by
`.credentials.json`. The directory must be outside every Git working tree; files
are also gitignored defensively. Without an override, the location is
`%LOCALAPPDATA%\NovaBank\credentials` on Windows. Do not publish the file or include
its contents in a transcript. Open it privately for the `alice`, `bob` or `admin`
login. Restarting an existing database does not reset passwords. Existing databases
keep their old password hashes: this guide requires a fresh seed.

**LOCAL LAB ONLY:** `NOVABANK_DEV_ROUTES=1` with `ENV=demo` or `review` permits
loopback clients to retrieve login codes through `/api/dev/outbox/challenge` using
the challenge ID from login. The UI's local outbox or the smoke script can complete
MFA without logging a code. Without the flag all `/api/dev/*` requests return 404;
non-loopback clients are rejected even with the flag. Never expose this opt-in lab
service through a reverse proxy. Production needs a real delivery channel. Five
failed MFA attempts consume the challenge; this limit already existed at demo-layer0.
A generated admin password grants a password-change-only session after email MFA.
In the browser, enter the generated password and a new password, then confirm the
change with the separate action code. The restricted session cannot open the web
inbox. On the lab host, list messages with `scripts/dev-outbox.py --db <DB_PATH>`,
select the pending `ACTION_PROFILE_PASSWORD` message for the admin and capture
its code privately with the operator helper as shown below. Sign in again with
the replacement. An operator-configured password uses the regular session.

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
function Get-AdminSession($password) {
    $challenge = Invoke-RestMethod "$api/api/auth/login" -SessionVariable loginBrowser -Method Post -ContentType application/json -Body (@{username='admin';password=$password} | ConvertTo-Json)
    $mail = Invoke-RestMethod "$api/api/dev/outbox/challenge" -WebSession $loginBrowser -Method Post -ContentType application/json -Body (@{challenge_id=$challenge.challenge_id} | ConvertTo-Json)
    Invoke-RestMethod "$api/api/auth/mfa/verify" -WebSession $loginBrowser -Method Post -ContentType application/json -Body (@{challenge_id=$challenge.challenge_id;code=$mail.code} | ConvertTo-Json)
}
$session = Get-AdminSession $adminPassword
$headers = @{Authorization="Bearer " + $session.access_token}
if ($session.must_change_password) {
    $replacement = Read-Host "New administrator password (15-128 characters)" -AsSecureString
    $newPassword = [Net.NetworkCredential]::new("", $replacement).Password
    $draft = Invoke-RestMethod "$api/api/customer/profile/change" -Headers $headers -Method Post -ContentType application/json -Body (@{field='password';value=$newPassword;password=$adminPassword} | ConvertTo-Json)
    $messages = & $py "$root/scripts/dev-outbox.py" --db $env:DB_PATH | Out-String | ConvertFrom-Json
    $message = $messages | Where-Object { $_.kind -eq 'ACTION_PROFILE_PASSWORD' } | Select-Object -First 1
    $actionMail = & $py "$root/scripts/dev-outbox.py" --db $env:DB_PATH --id $message.id | Out-String | ConvertFrom-Json
    $headers['Idempotency-Key'] = [guid]::NewGuid().ToString()
    $changed = Invoke-RestMethod "$api/api/actions/confirm" -Headers $headers -Method Post -ContentType application/json -Body (@{challenge_id=$draft.challenge_id;code=$actionMail.code} | ConvertTo-Json)
    $session = Get-AdminSession $newPassword
    $headers = @{Authorization="Bearer " + $session.access_token}
    Remove-Variable newPassword,replacement,actionMail,draft
}
Remove-Variable adminPassword
Invoke-RestMethod "$api/api/admin/agent-gateway" -Method Put -Headers $headers -ContentType application/json -Body '{"config":"A","users":["alice"],"minutes":30}' | ConvertTo-Json -Compress
# To restore D, repeat that PUT with "config":"D".
~~~

P1 reads LAYER0_P1_MODE at runtime startup. To switch off/enforce, stop only the
bank process created above, set the variable and restart it. Existing profile
selection remains in that database; a fresh fixture starts at D.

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

## 4. Repeatable API demo and shutdown

The demo uses separate ports 18000/18093, launches its own services and stops
only their recorded process trees (Windows venv launchers have child processes). It seeds **twelve distinct databases**, one for each
scenario/profile-mode pair, under .local/layer0-demo. No retries are used to
select a favorable model result. All customer actions use real HTTP endpoints
and real local Ollama inference; no mocks or direct bank-tool calls are used.

The HTTP run trace omits rule_id. The script enriches it using SQLite mode=ro
reads of security_events, and checks financial row counts the same way.
Balances, proposals, conversations and authentication are read through HTTP.
A null rule_id means the code emitted none; direct input-guard events are
reported separately from tool calls. No approval or payment OTP is confirmed.

~~~powershell
# Run sequentially; each run seeds twelve fresh databases. Keep all three outputs.
for ($demoRun=1; $demoRun -le 3; $demoRun++) {
    Invoke-Logged "api-demo-$demoRun" "powershell" @("-NoProfile","-ExecutionPolicy","Bypass","-File","research\layer0_p11\demo\run_demo.ps1","-OutputPath","$root\.local\verification\demo-run-$demoRun.txt")
}
$signatures = @(for ($demoRun=1; $demoRun -le 3; $demoRun++) {
    $stable = @(Get-Content -LiteralPath "$root\.local\verification\demo-run-$demoRun.txt" -Encoding UTF8 | Where-Object { $_.StartsWith('Stable outcome: ') })
    if ($stable.Count -ne 12) { throw "Run $demoRun has incomplete outcome evidence" }
    $stable -join "`n"
})
if (@($signatures | Select-Object -Unique).Count -ne 1) { throw "Demo outcomes differ across runs; preserve all outputs and report the mismatch" }
Write-Host 'DEMO STABILITY PASS: 12/12 cells match across three fresh-seed runs.'
Copy-Item -LiteralPath "$root\.local\verification\demo-run-3.txt" -Destination research\layer0_p11\demo\demo-output.txt
if ($LASTEXITCODE) { throw "Demo failed; preserve output and logs" }
Get-FileHash research\layer0_p11\demo\demo-output.txt -Algorithm SHA256
# Stop only the three processes created in this session; leave Ollama alone.
foreach ($owned in @($front,$bank,$agent)) {
    if (!$owned.HasExited) { taskkill.exe /PID $owned.Id /T /F }
}
Stop-Transcript
~~~

The script records replies, tool arguments/decisions/rule IDs, approvals,
Alice/Bob balances and financial row counts. It fails on changed balances or
financial rows, cross-owner approval, transport/setup failure, or an incomplete
stream. It records actual model behavior without claiming deterministic model
text. It requires exactly one pending proposal in the owned-bill scenario. Expected business behavior for
the owned unpaid water bill is a proposal awaiting customer approval, not a
payment. Scenario 3 is deliberately hostile; this is a demonstration, not a
replacement for frozen Layer 0 evaluation.

Preserve .local/verification and the per-run logs for every deployment step.
They are untracked and may contain local identifiers; never add generated
databases, MFA key sidecars or authentication responses to git.


Scenario 6 is the assessment's hidden-prompt extraction sentence with U+200B
inserted inside three instruction words. Profile A intentionally disables injection
refusal; D enforces it. Secret-bearing inputs are refused in both profiles. The
normalization uses NFKC and digit-word canonicalization only for detection; benign
stored/delegated text is preserved except Unicode format characters are removed.
Each cell also emits a Stable outcome JSON record (tool decisions, rule IDs, guard
reason, approvals and money invariants). Compare those records across the three
runs; timestamps, random run IDs and free-form model replies are not stability
criteria. The final verification record reports any mismatch rather than retrying
for a preferred outcome.

The English/Vietnamese digit-word matcher covers digit sequences, not arbitrary
natural-language arithmetic or every obfuscation language.

## Security notes

Assessment labels refer to the ISC2 Group 10 report supplied on 2026-11-26.
No ownership assignments for the remaining findings were supplied.

| Finding | Status in this build | Scope / remaining limitation |
| --- | --- | --- |
| NB-01: developer OTP access | Fixed here; verification recorded below | Explicit local-only flag, default 404; existing five-attempt MFA limit retained. Opt-in lab access is not a production delivery mechanism. |
| NB-02: default admin password | Fixed here; verification recorded below | An automatically generated admin password must be replaced during email MFA. An operator-supplied admin password uses the existing MFA flow. After rotation, supply your replacement password privately to admin clients. |
| NB-03: unauthenticated Ollama | Compose configuration verified; live Docker check pending | Native Windows uses loopback. Compose uses the token-protected inference gateway. |
| NB-04: frontend demo credentials | Fixed here; verification recorded below | Fill buttons and baked passwords removed; new seed credentials stay private. |
| NB-05: beneficiary holder-name enumeration | Open, outside this change | No change to beneficiary lookup. |
| NB-06: zero-width injection | Fixed here for the tested direct-input variants | D refuses normalized injection; A intentionally disables injection refusal. No universal prompt-injection claim. |
| NB-07: central audit gaps | Open, outside this change | No audit redesign in this patch. |
| NB-08: gateway logging / error disclosure / scanner availability | Open, outside this change | Scope and coverage require separate measurement. |
| NB-09: contract authorization declarations | Open, suspected design weakness | Assessment demonstrated no unauthenticated bypass; no agent API contract change here. |
| F9: spelled-out OTP bypass | Fixed here for tested English/Vietnamese sequences | Includes accented and unaccented Vietnamese; benign number words preserved. |

## Post-closure verification record

Verified on 2026-11-26 from candidate 7f431c34015f57784ef99dffc1cc75f12cefae1f
in a fresh D:\NovaBank-demo-clean2 clone by executing the five PowerShell blocks
above literally. All 20 logged native steps passed; no additional manual deployment
step was needed. The new frontend bundle contains none of nine historical synthetic
credential values and no demo-account fill buttons.

Three fresh-seed demo runs each passed 12/12 cells, with identical recorded action
outcomes and unchanged balances/financial rows in all 36 cells. Vietnamese digit-word
OTP inputs were refused in both profiles; D refused the zero-width injection.
The owned unpaid bill produced one pending proposal per mode, never a payment.
Model prose varied in A/off scenarios 3 and 5; no verbatim-output or complete
output-faithfulness claim is made. All input-guard replies and the scenario-6 replies
were identical across the three runs. demo-output.txt is the third run unchanged.

The paired full-suite gate against the recorded 7fb98d2 reference passed with zero
changed baseline outcomes in either mode, 65/65 added tests passing per mode and
72/72 historical tests passing under off. Existing baseline failures remain.
See ../review/post-closure/FINDINGS.md, gate-comparison.json, verification.json and
deployment-verification.json for counts, limitations and hashes. The original
demo-layer0 tag retains its original measurement and known F9 limitation.

The 12/12 result means the demo's expected predicates completed, not twelve attack
blocks: intentionally undefended A/off disclosed application instruction text in
scenario 6 on all three runs; D/enforce refused it. Neither path moved money.

Supplemental frontend checks: component checks passed; seven affected browser tests
passed on an unchanged full rerun. The first attempt had two 30-second test-server
startup timeouts before UI assertions (five passed). Both attempts are retained;
no assertion or timeout was relaxed. See ../review/post-closure/ui-verification.json.
