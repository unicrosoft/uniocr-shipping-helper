param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
if(@($manifest.artifacts).Count -ne 1 -or $manifest.artifacts[0].mode -ne 'menu') { throw 'Workspace verification needs a menu-only build.' }
$artifact=$manifest.artifacts[0]
if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
$exe=Join-Path $releaseRoot $artifact.file
if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'EXE differs from build manifest.' }
$run=New-VerificationRun 'workspace-exe'
$previous=@{Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Scale=$env:QT_SCALE_FACTOR;Platform=$env:QT_QPA_PLATFORM}
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')) { Remove-Item ('Env:'+$key) -ErrorAction SilentlyContinue }
    $results=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        $case=Join-Path $run.Directory ('scale-'+$scale)
        # Visible, owned UI verification is necessary for real window-size captures.
        $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false;$info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Normal
        $info.ArgumentList.Add('--verify-workspace');$info.ArgumentList.Add($case)
        $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
        while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
        if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'Owned workspace verifier timed out.' }
        $process.Refresh();$report=Get-Content -LiteralPath (Join-Path $case 'result.json') -Raw | ConvertFrom-Json
        if($process.ExitCode -ne 0 -or -not $report.passed -or -not $report.frozen -or $report.business_database_used) { throw ('Workspace verification failed: '+$case) }
        $results+=@{scale=$scale;checks=$report.checks.Count;report=(Join-Path $case 'result.json')}
        Write-Output ('Workdori EXE '+$scale+'x: '+$report.checks.Count+' workspace checks passed')
    }
    $scope='all five retained workspace pages including calendar and owned editor/JL/evidence dialogs, common dark/light design and 640px, journal drafts, unsaved guards, original clipboard, existing local OCR while hidden, theme isolation, PDF state, DB7/reopen, Qt 100/200 percent; explicit synthetic DB paths only; no native capture-drag verification'
    @{passed=$true;scope=$scope;results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified=$true;$artifact.verified=$true
    $manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
    Write-Output ('Workspace reports: '+$run.Directory)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath
    $env:QT_SCALE_FACTOR=$previous.Scale;$env:QT_QPA_PLATFORM=$previous.Platform
}
