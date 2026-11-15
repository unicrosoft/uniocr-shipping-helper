param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
if(@($manifest.artifacts).Count -ne 1 -or $manifest.artifacts[0].mode -ne 'menu') { throw 'Calendar verification needs a menu-only build.' }
$artifact=$manifest.artifacts[0]
if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
$exe=Join-Path $releaseRoot $artifact.file
if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'EXE differs from build manifest.' }
$run=New-VerificationRun 'calendar-exe'
$previous=@{Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Scale=$env:QT_SCALE_FACTOR;Platform=$env:QT_QPA_PLATFORM}
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')) { Remove-Item ('Env:'+$key) -ErrorAction SilentlyContinue }
    $results=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        $case=Join-Path $run.Directory ('scale-'+$scale)
        foreach($phase in @('create','reopen')) {
            # Visible owned windows are necessary for the native layout screenshots.
            $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false;$info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Normal
            $info.ArgumentList.Add('--verify-work-calendar');$info.ArgumentList.Add($case)
            $info.ArgumentList.Add('--calendar-phase');$info.ArgumentList.Add($phase)
            $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
            while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
            if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'Owned calendar verifier timed out.' }
            $process.Refresh();$path=Join-Path $case ($phase+'.json')
            $report=Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
            if($process.ExitCode -ne 0 -or -not $report.passed -or -not $report.frozen -or $report.business_database_used) { throw ('Calendar verification failed: '+$path) }
            $results+=@{scale=$scale;phase=$phase;checks=$report.checks.Count;report=$path}
            Write-Output ('Calendar EXE '+$scale+'x '+$phase+': '+$report.checks.Count+' checks passed')
        }
    }
    $scope='Approved calendar UI with real SQLite persistence: separate month list/detail and fixed actions, seven horizontal week columns with independent scroll and bounded folding detail, two-line day title and full literal document, native check/select separation, date reset and same-day scroll retention, explicit recurring edit/delete preserving prior completed history, empty/one/24+ records, save failure, retained module tabs/journal draft, dark/light, native 1920x1080 and 640x480, Qt 100/200, fresh process verifies checked/reopened states and timestamps, DB7/journal DB1/calendar DB2 preservation. No full OCR/capture/tray regression claim.'
    @{passed=$true;scope=$scope;results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified=$true;$artifact.verified=$true
    $manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
    Write-Output ('Calendar verification reports: '+$run.Directory)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath
    $env:QT_SCALE_FACTOR=$previous.Scale;$env:QT_QPA_PLATFORM=$previous.Platform
}
