param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
$run=New-VerificationRun 'dashboard-exe'
$previous=@{Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Scale=$env:QT_SCALE_FACTOR}
$temporary=Set-ProjectTemp ('dashboard-exe-'+$run.Id)
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    $results=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        foreach($artifact in $manifest.artifacts) {
            if($artifact.mode -notin @('menu','shipping')){throw 'This verifier covers shipping and menu only.'}
            if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file){throw 'Invalid executable filename.'}
            $exe=Join-Path $releaseRoot $artifact.file
            if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256){throw 'EXE differs from build manifest.'}
            $case=Join-Path $run.Directory ($artifact.mode+'-scale-'+$scale)
            $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false
            $info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Hidden
            $info.ArgumentList.Add('--verify-dashboard');$info.ArgumentList.Add($case)
            $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
            while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 120) { }
            if(-not $process.HasExited){$process.Kill();$process.WaitForExit();throw 'The owned dashboard probe timed out.'}
            $process.Refresh()
            $report=Join-Path $case 'result.json'
            $result=Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
            if($process.ExitCode -ne 0 -or -not $result.passed -or -not $result.frozen -or $result.business_database_used){throw ('Dashboard EXE check failed: '+$report)}
            $results+=@{mode=$artifact.mode;scale=$scale;checks=$result.checks.Count;report=$report}
            Write-Output ($artifact.mode+' EXE '+$scale+'x: '+$result.checks.Count+' checks passed')
        }
    }
    @{passed=$true;scope='dashboard counts filters actions and responsive UI';results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified=$true
    $manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue 'dashboard counts filters actions and responsive UI' -Force
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    foreach($artifact in $manifest.artifacts){$artifact.verified=$true}
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
    Write-Output ('Verified reports: '+$run.Directory)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath;$env:QT_SCALE_FACTOR=$previous.Scale
    Restore-ProjectTemp $temporary
}
