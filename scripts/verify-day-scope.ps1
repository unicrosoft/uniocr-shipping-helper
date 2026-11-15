param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
if(@($manifest.artifacts).Count -ne 1 -or $manifest.artifacts[0].mode -notin @('menu','shipping')) { throw 'Choose a single integrated or shipping build.' }
$artifact=$manifest.artifacts[0]
if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
$exe=Join-Path $releaseRoot $artifact.file
if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'EXE differs from build manifest.' }
$run=New-VerificationRun 'day-scope-exe'
$previous=@{Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Scale=$env:QT_SCALE_FACTOR;Platform=$env:QT_QPA_PLATFORM}
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')) { Remove-Item ('Env:'+$key) -ErrorAction SilentlyContinue }
    $results=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        $case=Join-Path $run.Directory ('scale-'+$scale)
        foreach($phase in @('create','reopen')) {
            $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false;$info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Normal
            $info.ArgumentList.Add('--verify-day-scope');$info.ArgumentList.Add($case)
            $info.ArgumentList.Add('--scope-phase');$info.ArgumentList.Add($phase)
            $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
            while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
            if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'Owned scope verifier timed out.' }
            $process.Refresh();$file=if($phase -eq 'create') {'result.json'} else {'reopen.json'}
            $path=Join-Path $case $file
            $report=Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
            if($process.ExitCode -ne 0 -or -not $report.passed -or -not $report.frozen -or $report.business_database_used) { throw ('Scope verification failed: '+$path) }
            $results+=@{scale=$scale;phase=$phase;checks=$report.checks.Count;report=$path}
            Write-Output ($artifact.mode+' EXE '+$scale+'x '+$phase+': '+$report.checks.Count+' checks passed')
        }
    }
    $scope='Approved day schedules and all-period unconfirmed deliveries, shared card/list/review identities, retained preparation and other card policies, receipt-only future/undated registration focus, explicit delivery confirmation and unsaved memo protection, original items/tasks/history, dark/light and native 100/200 responsive UI, separate EXE process reopen, DB7. Synthetic only; no actual business DB or full OCR/capture/library suite claim.'
    @{passed=$true;exe_sha256=$artifact.sha256;scope=$scope;results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified=$true;$artifact.verified=$true
    $manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
    Write-Output ('Scope verification reports: '+$run.Directory)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath
    $env:QT_SCALE_FACTOR=$previous.Scale;$env:QT_QPA_PLATFORM=$previous.Platform
}
