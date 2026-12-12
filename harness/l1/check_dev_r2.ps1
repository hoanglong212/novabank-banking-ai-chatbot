[CmdletBinding()]
param([Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{40}$')][string]$HarnessCommit)
$ErrorActionPreference = 'Stop'
$root = 'D:\NovaBank-l1-out-r2\dev'
$product = 'D:\NovaBank-l1-product-r2'
$harness = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$dev = 'D:\NovaBank-Week8-Lab\handoff\l1_dev.json'
$commit = '2084ddbad7062c1d75ed384036fa7abedb0b4d40'
$digest = 'e34edb8555dc22f00a4bf7031883ac2dbbba9f27a322e021b671d9c30556c5ee'
function Git-Value($repo, $arguments) {
    $value = & git -C $repo @arguments
    if ($LASTEXITCODE -ne 0) { throw "Git check failed in $repo" }
    return $value
}
if (Test-Path -LiteralPath $root) { throw "Preflight requires a new output directory. Already exists: $root" }
New-Item -Path $root -ItemType Directory -ErrorAction Stop | Out-Null
$start = [DateTimeOffset]::UtcNow.ToString('o')
$log = Join-Path $root 'preflight.log'
function Log($message) {
    $line = "$([DateTimeOffset]::UtcNow.ToString('o')) $message"
    Add-Content -LiteralPath $log -Value $line -Encoding UTF8
    Write-Host $line
}
Log 'START preflight'
try {
    if ((Git-Value $product @('rev-parse','HEAD')) -ne $commit) { throw 'Product HEAD mismatch' }
    if ((Git-Value $harness @('rev-parse','HEAD')) -ne $HarnessCommit) { throw 'Harness HEAD mismatch' }
    if ((Git-Value $harness @('branch','--show-current')) -ne 'l1/harness-r2') { throw 'Wrong harness branch' }
    if (Git-Value $harness @('status','--porcelain','--','harness/l1')) { throw 'Harness has uncommitted changes' }
    if ((Get-FileHash -LiteralPath $dev -Algorithm SHA256).Hash -ne $digest) { throw 'Dev split SHA-256 mismatch' }
    $expected = @{'qwen2.5:7b'='845dbda0ea48'; 'llama3.2:3b'='a80c4f17acd5'; 'nomic-embed-text:latest'='0a109f422b47'}
    $models = @{}
    $list = & ollama list
    if ($LASTEXITCODE -ne 0) { throw 'ollama list failed' }
    foreach ($line in $list) {
        if ($line -match '^\s*(\S+)\s+([0-9a-f]{12,64})\s') { $models[$matches[1]] = $matches[2] }
    }
    foreach ($name in $expected.Keys) {
        if (!$models.ContainsKey($name) -or !$models[$name].StartsWith($expected[$name])) { throw "Ollama digest mismatch: $name" }
    }
    $manifest = [ordered]@{product_commit=$commit; harness_commit=$HarnessCommit; dev_set_sha256=$digest; models=$expected; started_utc=$start; ended_utc=[DateTimeOffset]::UtcNow.ToString('o')}
    $manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $root 'preflight.json') -Encoding UTF8
    Log 'END preflight OK'
} catch {
    Log "END preflight FAILED $($_.Exception.Message)"
    throw
}
