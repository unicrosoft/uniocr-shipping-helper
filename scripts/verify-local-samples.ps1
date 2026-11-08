param([Parameter(Mandatory=$true)][string]$Config,[string]$Exe='')
. (Join-Path $PSScriptRoot 'common.ps1')
$python=Get-ProjectPython
$manifest=(Resolve-Path -LiteralPath $Config).Path
$run=New-VerificationRun 'samples'
$previous=@{Path=$env:PATH;PythonHome=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH}
$summary=@{Passed=$false;Mode='source';ManifestSHA256=(Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash}
$executable=$python
$arguments=@((Join-Path $AppRoot 'app.py'),'--verify-local-samples',$manifest)
if ($Exe) {
    $source=(Resolve-Path -LiteralPath $Exe).Path
    $isolated=Join-Path $ProjectRoot ('.local\standalone\samples-'+$run.Id)
    New-Item -ItemType Directory -Path $isolated | Out-Null
    $executable=Join-Path $isolated 'UniOCR.exe'
    Copy-Item -LiteralPath $source -Destination $executable
    $arguments=@('--verify-local-samples',$manifest)
    $summary.Mode='standalone-exe';$summary.SHA256=(Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash
}
try {
    if ($Exe) {
        $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
        Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
        Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    }
    & $executable @arguments | Out-Null
    $exit=$LASTEXITCODE
    $report=Get-Content -LiteralPath (Join-Path (Split-Path -LiteralPath $manifest) 'sample-verification.json') -Raw | ConvertFrom-Json
    $report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $run.Directory 'result.json') -Encoding utf8
    if ($exit -ne 0 -or -not $report.passed -or -not $report.originals_unchanged -or -not $report.temporary_db_removed -or $report.production_db_opened) {throw 'Local sample checks failed; see content-free result.json.'}
    $summary.Passed=$true;$summary.Inputs=$report.cases.Count;$summary.Checks=$report.checks
    $summary.AutomaticShipments=$report.automatic_shipments
    Write-Output ('Local sample GUI verified: '+$run.Directory)
} finally {
    $summary | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.PythonHome;$env:PYTHONPATH=$previous.PythonPath
}
