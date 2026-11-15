param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
if(@($manifest.artifacts).Count -ne 1 -or $manifest.artifacts[0].mode -ne 'menu') { throw 'Needs a menu-only release.' }
$artifact=$manifest.artifacts[0]
if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid EXE filename.' }
$exe=Join-Path $releaseRoot $artifact.file
if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'EXE hash mismatch.' }
$run=New-VerificationRun 'common-backup-exe'
$previous=@{Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Scale=$env:QT_SCALE_FACTOR;Platform=$env:QT_QPA_PLATFORM}
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')) { Remove-Item ('Env:'+$key) -ErrorAction SilentlyContinue }
    $results=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        $case=Join-Path $run.Directory ('scale-'+$scale)
        foreach($phase in @('create','reopen','returned')) {
            $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false;$info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Normal
            $info.ArgumentList.Add('--verify-common-backup');$info.ArgumentList.Add($case)
            $info.ArgumentList.Add('--backup-phase');$info.ArgumentList.Add($phase)
            $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
            while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
            if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'Owned backup verifier timed out.' }
            $process.Refresh();$path=Join-Path $case ($phase+'.json')
            $report=Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
            if($process.ExitCode -ne 0 -or -not $report.passed -or -not $report.frozen -or $report.business_database_used) { throw ('Failed: '+$path) }
            $results+=@{scale=$scale;phase=$phase;checks=$report.checks.Count;report=$path}
            Write-Output ('Common backup EXE '+$scale+'x '+$phase+': '+$report.checks.Count+' checks passed')
        }
    }
    $scope='Integrated common backup: synthetic shipping DB7 with embedded original request/proof, saved manual JL body and checklist completion, journal DB1 with completed todo and calendar DB1 with occurrence completion; settings; real manual backup, Qt non-native picker of an external archive, explicit reinspection, damaged/foreign workspace refusal, original legacy reader reinspection, unsaved veto, explicit confirmation/shutdown/full restore, fresh process reopen, restore-before recovery, second fresh process; dark/light, Qt 100/200 and small dialog. Existing archive format and identity protection retained. No actual business DB, Windows-native picker automation, full OCR/capture/tray suite.'
    @{passed=$true;scope=$scope;results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified=$true;$artifact.verified=$true
    $manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
    Write-Output ('Common backup reports: '+$run.Directory)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath
    $env:QT_SCALE_FACTOR=$previous.Scale;$env:QT_QPA_PLATFORM=$previous.Platform
}
