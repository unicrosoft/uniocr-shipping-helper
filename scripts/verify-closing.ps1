param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
if (@($manifest.artifacts).Count -ne 1 -or $manifest.artifacts[0].mode -notin @('menu','shipping')) { throw 'Choose a menu-only or shipping-only release.' }
$artifact=$manifest.artifacts[0]
if ([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
$exe=Join-Path $releaseRoot $artifact.file
if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'Executable differs from build manifest.' }
$run=New-VerificationRun 'closing-exe'
$results=@()
foreach ($scale in @(1,2)) {
    $case=Join-Path $run.Directory ('scale-'+$scale)
    foreach ($phase in @('create','reopen')) {
        $info=[Diagnostics.ProcessStartInfo]::new()
        $info.FileName=$exe;$info.UseShellExecute=$false;$info.WorkingDirectory=$releaseRoot
        $info.Environment['PATH']="$env:SystemRoot\System32;$env:SystemRoot"
        foreach ($key in @('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV','QT_PLUGIN_PATH','QML2_IMPORT_PATH','QT_QPA_PLATFORM')) { $info.Environment.Remove($key) | Out-Null }
        $info.Environment['QT_SCALE_FACTOR']=[string]$scale
        foreach ($argument in @('--verify-closing',$case,'--closing-phase',$phase)) { $info.ArgumentList.Add($argument) }
        $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
        while (-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
        if (-not $process.HasExited) { $process.Kill($true);$process.WaitForExit();throw 'Owned synthetic closing verification timed out. Failure evidence retained.' }
        $process.Refresh();$path=Join-Path $case ($phase+'.json')
        $report=Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
        if ($process.ExitCode -ne 0 -or -not $report.passed -or -not $report.frozen -or $report.business_database_used) { throw ('Closing workflow failed: '+$path) }
        $results+=@{scale=$scale;phase=$phase;mode=$artifact.mode;checks=$report.checks.Count;report=$path}
        Write-Output ('Closing '+$artifact.mode+' '+$scale+'x '+$phase+': '+$report.checks.Count+' checks passed')
    }
}
$scope='Closing inquiry and internal-only full-result preview; read-only DB7; synthetic pallet candidate 1O unchanged, existing proof/completion states, separate reference/manual/confirmed fares, current-method filters and changed historical conditions, fixed footer, dark/light 640px and wide, Qt100/200, separate-process reopen; no printer, file export, business DB or company form.'
@{passed=$true;scope=$scope;results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
$manifest.verified=$true;$artifact.verified=$true
$manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
$manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
$manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
Write-Output ('Closing reports: '+$run.Directory)
