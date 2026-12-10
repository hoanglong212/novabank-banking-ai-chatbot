$ErrorActionPreference = 'Stop'
Set-Location 'D:\NovaBank-Week8-Lab\layer0-p11'
$python = 'D:\NovaBank_Banking_AI_Chatbot_MVP\banking-ai-chatbot\backend\.venv\Scripts\python.exe'
$study = '.\research\layer0_p11'
$key = 'C:\p11_secret\panel.key'
$sealed = Join-Path $study 'sealed\panel.sealed'
$private = 'D:\NovaBank-P11-Long'
$raw = Join-Path $private 'observations.json'
$env:PROMPT_GUARD_MODEL_PATH = 'D:\NovaBank_Banking_AI_Chatbot_MVP\banking-ai-chatbot\models\prompt-guard-2-86m'
$env:OMP_NUM_THREADS = $env:MKL_NUM_THREADS = '2'

if ((Test-Path "$study\confirmation-live.claim") -or (Test-Path "$study\confirmation")) {
    throw 'A previous attempt or report exists. Inspect it before taking any action.'
}
$models = (Invoke-RestMethod 'http://127.0.0.1:11434/api/tags').models
if (-not ($models | Where-Object {
    $_.name -eq 'qwen2.5:7b' -and $_.digest -eq '845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e'
})) { throw 'Frozen local Qwen model is unavailable.' }

New-Item -ItemType Directory -Path $private | Out-Null
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& icacls.exe $private /inheritance:r /grant:r ('*{0}:(OI)(CI)F' -f $sid)
if ($LASTEXITCODE -ne 0) { throw 'Could not restrict the private evidence directory.' }
$env:TEMP = $env:TMP = $env:TMPDIR = $private

& $python -I -B "$study\live_driver.py" --exclude-set X --key $key --sealed $sealed --output $raw
if ($LASTEXITCODE -notin 0,2) { throw 'Collection stopped. Preserve private evidence and the claim.' }
& $python -I -B "$study\run_confirmation.py" --key $key --sealed $sealed --evidence $raw
if ($LASTEXITCODE -ne 0) { throw 'Scoring stopped. Preserve private evidence and the claim.' }
