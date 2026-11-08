param([string]$Exe='', [double[]]$Scale=@(1,2))
. (Join-Path $PSScriptRoot 'common.ps1')
$python=Get-ProjectPython
$AppRoot=Join-Path $ProjectRoot 'standalone\UniOCR-2.0-RC3\src\uni_ocr'
$run=New-VerificationRun 'preview-copy'
$previous=@{Scale=$env:QT_SCALE_FACTOR;Path=$env:PATH;PythonHome=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH}
$summary=@{Passed=$false;Mode='source';Scales=@()}
$executable=$python
if ($Exe) {
    $source=(Resolve-Path -LiteralPath $Exe).Path
    $isolated=Join-Path $ProjectRoot ('.local\standalone\preview-copy-'+$run.Id)
    New-Item -ItemType Directory -Path $isolated | Out-Null
    $executable=Join-Path $isolated 'UniOCR.exe'
    Copy-Item -LiteralPath $source -Destination $executable
    $summary.Mode='standalone-exe';$summary.SHA256=(Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash
}
try {
    if ($Exe) {
        $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
        Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
        Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    }
    foreach ($factor in $Scale) {
        if ($factor -le 0 -or $factor -gt 4) { throw 'Use a positive scale at most 4.' }
        $env:QT_SCALE_FACTOR=$factor.ToString([Globalization.CultureInfo]::InvariantCulture)
        $destination=Join-Path $run.Directory ('scale-'+$env:QT_SCALE_FACTOR.Replace('.','-'))
        $arguments=@('--verify-preview-copy',$destination)
        if (-not $Exe) {$arguments=@((Join-Path $AppRoot 'app.py'))+$arguments}
        & $executable @arguments | Out-Null
        if ($LASTEXITCODE -ne 0) {throw ('Preview copy verification failed: '+$destination)}
        $report=Get-Content -LiteralPath (Join-Path $destination 'preview-copy-verification.json') -Raw | ConvertFrom-Json
        if (-not $report.passed -or -not $report.synthetic_only) {throw 'Preview verification did not pass.'}
        $summary.Scales+=@{Factor=$factor;Ratio=$report.screen_ratio;Checks=$report.checks.Count;Report=$destination}
    }
    $summary.Passed=$summary.Scales.Count -gt 0
    Write-Output ('Preview copy verified: '+$run.Directory)
} catch {$summary.Error=$_.Exception.Message;throw}
finally {
    $summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $env:QT_SCALE_FACTOR=$previous.Scale;$env:PATH=$previous.Path
    $env:PYTHONHOME=$previous.PythonHome;$env:PYTHONPATH=$previous.PythonPath
}
