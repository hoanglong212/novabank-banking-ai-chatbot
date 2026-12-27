# Run from a fresh checkout after starting the local Compose project.
[CmdletBinding()]
param([switch]$Chat, [int]$WaitSeconds = 180)

$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    function Invoke-Docker {
        & docker @args
        if ($LASTEXITCODE -ne 0) { throw "Docker command failed (exit $LASTEXITCODE)." }
    }

    $services = @(Invoke-Docker compose config --services)
    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    foreach ($service in $services) {
        $id = Invoke-Docker compose ps --all --quiet $service
        if (-not $id) { throw "Missing container for $service." }
        do {
            $state = Invoke-Docker inspect --format '{{.State.Status}}:{{.State.ExitCode}}:{{if .State.Health}}{{.State.Health.Status}}{{end}}' $id
            if ($service -eq 'init' -and $state -eq 'exited:0:') { break }
            if ($service -ne 'init' -and $state -eq 'running:0:healthy') { break }
            if ($state -match '^(exited|dead):' -or (Get-Date) -ge $deadline) {
                throw "$service reported $state. See docker compose logs $service."
            }
            Start-Sleep -Seconds 2
        } while ($true)
        Write-Output "$service $state"
    }

    $endpoint = Invoke-Docker compose port frontend 8080
    $origin = "http://$endpoint"
    $ready = Invoke-RestMethod "$origin/api/ready" -TimeoutSec 15
    if ($ready.status -ne 'ready' -or $ready.llm_provider -ne 'ollama' -or $ready.model -ne 'qwen2.5:7b') {
        throw 'Bank readiness did not confirm the pinned planner.'
    }
    $health = Invoke-RestMethod "$origin/api/health" -TimeoutSec 120
    if ($health.source_scanner.status -notin @('up', 'down')) { throw 'Missing scanner status.' }
    Write-Output "Bank ready. Source scanner $($health.source_scanner.status)."

    $tags = Invoke-Docker compose exec -T bank-model-client wget -qO- http://127.0.0.1:11434/api/tags
    $models = @((($tags -join '') | ConvertFrom-Json).models)
    $config = ((Invoke-Docker compose config --format json) -join '') | ConvertFrom-Json
    $initModels = @($config.services.init.environment.OLLAMA_MODEL,
                    $config.services.init.environment.DOCUMENT_READER_MODEL)
    # The initializer provisions the optional comparison model only when selected.
    $pins = @(Get-Content -LiteralPath deploy/models.sha256 | Where-Object {
        $modelName = ($_ -split '\s+')[1]
        $modelName -cne 'qwen3:8b' -or $modelName -cin $initModels
    })
    if ($models.Count -ne $pins.Count) { throw "Unexpected model count $($models.Count). Expected $($pins.Count)." }
    foreach ($pin in $pins) {
        $digest, $model = $pin -split '\s+'
        $match = @($models | Where-Object { $_.name -ceq $model -and $_.digest -ceq $digest })
        if ($match.Count -ne 1) { throw "Missing or mismatched digest for $model." }
        Write-Output "$model digest verified"
    }
    if ($Chat) {
        Get-Content -Raw -Encoding UTF8 scripts/smoke-agent.py | docker compose exec -T backend python - --compose
        if ($LASTEXITCODE -ne 0) { throw 'MFA login or real-model chat failed.' }
    }
} finally {
    Pop-Location
}
