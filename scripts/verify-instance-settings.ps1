param([string]$Exe = '', [double[]]$Scale = @(1, 2))
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$run = New-VerificationRun 'instance-settings'
$previous = @{ Scale=$env:QT_SCALE_FACTOR; Path=$env:PATH; PythonHome=$env:PYTHONHOME; PythonPath=$env:PYTHONPATH }
$summary = @{ Passed=$false; Mode='source'; Scales=@() }
$executable=$python
if ($Exe) {
    $source=(Resolve-Path -LiteralPath $Exe).Path
    $isolated=Join-Path $ProjectRoot ('.local\standalone\instance-settings-'+$run.Id)
    New-Item -ItemType Directory -Path $isolated | Out-Null
    $executable=Join-Path $isolated '출고도우미.exe'
    Copy-Item -LiteralPath $source -Destination $executable
    $summary.Mode='standalone-exe'
    $summary.SHA256=(Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash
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
        $destination=Join-Path $run.Directory ('scale-'+$env:QT_SCALE_FACTOR.Replace('.', '-'))
        $arguments=@('--verify-instance-settings',$destination)
        if (-not $Exe) { $arguments=@((Join-Path $AppRoot 'app.py'))+$arguments }
        & $executable @arguments | Out-Null
        if ($LASTEXITCODE -ne 0) { throw ('Instance settings verification failed at scale '+$factor) }
        $report=Get-Content -LiteralPath (Join-Path $destination 'instance-settings-verification.json') -Raw | ConvertFrom-Json
        if (-not $report.passed -or $report.shells.Count -ne 2 -or @($report.shells | Where-Object { -not $_.passed }).Count -gt 0) { throw 'Instance settings report failed.' }
        $summary.Scales+=@{ Factor=$factor; Ratio=$report.screen_ratio; Checks=$report.checks.Count;
            Shells=$report.shells.Count; Report=$destination }
    }
    $summary.Passed=$summary.Scales.Count -gt 0
    Write-Output ('Instance settings verified: '+$run.Directory)
} catch {
    $summary.Error=$_.Exception.Message
    throw
} finally {
    $summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $env:QT_SCALE_FACTOR=$previous.Scale
    $env:PATH=$previous.Path
    $env:PYTHONHOME=$previous.PythonHome
    $env:PYTHONPATH=$previous.PythonPath
}

