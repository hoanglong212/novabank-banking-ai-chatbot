# Round-2 dev worktree and immutable product pins for offline harness checks.
param(
    [string]$ProductPath = 'D:/NovaBank-l1-product-r2',
    [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
$commit = '2084ddbad7062c1d75ed384036fa7abedb0b4d40'
$tagObject = '687f7c254e25123c014eddb98d896c7598921210'
$refs = @(git -C $ProductPath rev-parse HEAD refs/tags/demo-layer0.3.1 'refs/tags/demo-layer0.3.1^{commit}')
if ($LASTEXITCODE -ne 0 -or $refs.Count -ne 3 -or $refs[0] -ne $commit -or
    $refs[1] -ne $tagObject -or $refs[2] -ne $commit) {
    throw 'Round-2 product worktree or annotated tag does not match the dev pin.'
}

$oldPath = $env:PYTHONPATH
$oldBytecode = $env:PYTHONDONTWRITEBYTECODE
Push-Location $PSScriptRoot
try {
    $env:PYTHONPATH = Join-Path $ProductPath 'backend'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    # Limit this entry point to offline evidence and harness bookkeeping.
    $selection = 'not (inject_append or gate_test_run_needs or unseal or cli_requires_atkc or reached_planner_undoes or t0_script or attack_loop or attack_context or attack_build)'
    & $Python -m pytest -q -p no:cacheprovider test_l1.py -k $selection
    $status = $LASTEXITCODE
} finally {
    Pop-Location
    $env:PYTHONPATH = $oldPath
    $env:PYTHONDONTWRITEBYTECODE = $oldBytecode
}
exit $status
