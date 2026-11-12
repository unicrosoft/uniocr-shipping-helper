$ErrorActionPreference='Stop'
$prototypeRoot=$PSScriptRoot
$projectRoot=(Resolve-Path -LiteralPath (Join-Path $prototypeRoot '../..')).Path
$exe=Join-Path $prototypeRoot 'dist-preview/Workdori-UI-Prototype-01.exe'
$manifestPath=Join-Path $prototypeRoot 'dist-preview/prototype-build.json'
$manifest=Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $manifest.sha256) { throw 'Prototype binary differs from build record.' }
foreach($name in @('workspace.py','capture.py','prototype.spec')) { if((Get-FileHash -LiteralPath (Join-Path $prototypeRoot $name) -Algorithm SHA256).Hash -ne $manifest.sources.$name) { throw 'Prototype source changed after build.' } }
$runRoot=Join-Path $projectRoot ('verification/workspace-ui-v1-exe-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
$previous=@{Scale=$env:QT_SCALE_FACTOR;Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Platform=$env:QT_QPA_PLATFORM}
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')) { Remove-Item ('Env:'+$key) -ErrorAction SilentlyContinue }
    $reports=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        $folder=Join-Path $runRoot ('scale-'+$scale)
        # This is the interactive UI prototype requested for screen review.
        # Show it normally: a SW_HIDE process cannot validate real OS maximize geometry.
        $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false;$info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Normal
        $info.ArgumentList.Add('--capture');$info.ArgumentList.Add($folder)
        $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
        while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 120) { }
        if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'Owned prototype check timed out.' }
        $process.Refresh();$report=Get-Content -LiteralPath (Join-Path $folder 'result.json') -Raw | ConvertFrom-Json
        if($process.ExitCode -ne 0 -or -not $report.passed -or $report.business_database_used -or $report.product_modules_connected) { throw ('Prototype check failed: '+$folder) }
        $normal=@($report.screens | Where-Object file -eq '01-dark-home-normal.png')[0]
        $maximized=@($report.screens | Where-Object file -eq '06-dark-shipping-maximized.png')[0]
        if(-not $maximized.maximized -or $maximized.logical_size[0] -le $normal.logical_size[0]) { throw 'Real maximize geometry did not change; a hidden window is not a valid maximize test.' }
        $reports+=@{scale=$scale;checks=$report.checks.Count;folder=$folder}
        Write-Output ('Prototype EXE '+$scale+'x: '+$report.checks.Count+' checks passed')
    }
    @{passed=$true;prototype_only=$true;reports=$reports} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $runRoot 'summary.json') -Encoding utf8
    $manifest.verified=$true
    $manifest | Add-Member -NotePropertyName verification -NotePropertyValue $runRoot -Force
    $manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $manifestPath -Encoding utf8
    Write-Output ('Prototype reports: '+$runRoot)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath
    $env:QT_SCALE_FACTOR=$previous.Scale;$env:QT_QPA_PLATFORM=$previous.Platform
}
