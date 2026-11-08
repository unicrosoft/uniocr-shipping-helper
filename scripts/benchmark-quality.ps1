param([int]$Repeats = 6)
. (Join-Path $PSScriptRoot 'common.ps1')
$python=Get-ProjectPython
$run=New-VerificationRun 'quality'
$previousEncoding=$env:PYTHONIOENCODING
Push-Location $ProjectRoot
try {
    $env:PYTHONIOENCODING='utf-8'
    & $python (Join-Path $PSScriptRoot 'check_environment.py') (Join-Path $run.Directory 'environment.json')
    if ($LASTEXITCODE -ne 0) { throw 'Pinned dependency/model validation failed.' }
    & $python -u (Join-Path $PSScriptRoot 'quality_benchmark.py') --output (Join-Path $run.Directory 'results') --repeats $Repeats `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'benchmark.log')
    if ($LASTEXITCODE -ne 0) { throw 'Quality measurement failed or is incomplete. Inspect the partial log and JSONL.' }
    Write-Output ('Quality report: '+(Join-Path $run.Directory 'results\report.html'))
} finally {
    $env:PYTHONIOENCODING=$previousEncoding
    Pop-Location
}
