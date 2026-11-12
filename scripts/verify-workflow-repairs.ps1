param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
$run=New-VerificationRun 'workflow-repairs-exe'
$results=@()
foreach($scale in @(1,2)) {
    foreach($artifact in $manifest.artifacts) {
        if($artifact.mode -notin @('menu','shipping')) { throw 'This workflow verifies shipping-capable modules only.' }
        if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
        $exe=Join-Path $releaseRoot $artifact.file
        if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'Executable differs from its build manifest.' }
        $case=Join-Path $run.Directory ($artifact.mode+'-scale-'+$scale)
        $info=[Diagnostics.ProcessStartInfo]::new()
        $info.FileName=$exe;$info.UseShellExecute=$false;$info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Normal
        $info.Environment['PATH']="$env:SystemRoot\System32;$env:SystemRoot"
        foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')) { $info.Environment.Remove($key) | Out-Null }
        $info.Environment['QT_SCALE_FACTOR']=[string]$scale
        $info.ArgumentList.Add('--verify-workflow-repairs');$info.ArgumentList.Add($case)
        $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
        while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
        if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'Owned workflow verification timed out.' }
        $process.Refresh()
        $report=Get-Content -LiteralPath (Join-Path $case 'result.json') -Raw | ConvertFrom-Json
        if($process.ExitCode -ne 0 -or -not $report.passed -or -not $report.frozen -or $report.business_database_used -or $report.db_format -ne 7 -or @($report.manual_corrections.PSObject.Properties).Count -ne 0) {
            throw ('Workflow verification failed: '+$case)
        }
        $results+=@{mode=$artifact.mode;scale=$scale;checks=$report.checks.Count;report=(Join-Path $case 'result.json');sha256=$artifact.sha256}
        Write-Output ($artifact.mode+' '+$scale+'x: '+$report.checks.Count+' workflow checks passed')
    }
}
$scope='one synthetic shipment from actual OCR registration/company selection through generated/manual JL copy, receipt OCR/content confirmation/task completion, pallet-slip candidates/content confirmation/task closure and reopen; real calendar-owned dialogs; Qt100/200; no native file-picker or IME test'
@{passed=$true;scope=$scope;results=$results} | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
$manifest.verified=$true
foreach($artifact in $manifest.artifacts) { $artifact.verified=$true }
$manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
$manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
$manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
Write-Output ('Workflow reports: '+$run.Directory)
