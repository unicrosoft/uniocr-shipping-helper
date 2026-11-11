param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
$run=New-VerificationRun 'proof-queue-exe'
$previous=@{Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Scale=$env:QT_SCALE_FACTOR;Platform=$env:QT_QPA_PLATFORM}
$temporary=Set-ProjectTemp ('proof-queue-exe-'+$run.Id)
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')) { Remove-Item ('Env:'+$key) -ErrorAction SilentlyContinue }
    $results=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        foreach($artifact in $manifest.artifacts) {
            if($artifact.mode -notin @('menu','shipping')) { throw 'Proof queue verifier covers menu and shipping only.' }
            if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
            $exe=Join-Path $releaseRoot $artifact.file
            if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'EXE differs from build manifest.' }
            $case=Join-Path $run.Directory ($artifact.mode+'-scale-'+$scale)
            $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false
            $info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Hidden
            $info.ArgumentList.Add('--verify-proof-queue');$info.ArgumentList.Add($case)
            $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
            while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
            if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'Owned proof queue verifier timed out.' }
            $process.Refresh()
            $report=Join-Path $case 'result.json'
            $result=Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
            if($process.ExitCode -ne 0 -or -not $result.passed -or -not $result.frozen -or $result.business_database_used) { throw ('Proof queue EXE check failed: '+$report) }
            $results+=@{mode=$artifact.mode;scale=$scale;checks=$result.checks.Count;report=$report}
            Write-Output ($artifact.mode+' EXE '+$scale+'x: '+$result.checks.Count+' proof queue checks passed')
        }
    }
    $scope='proof queue and current-data recheck; independent actions, guarded notes, no automatic OCR or approval, 105 rows, originals, existing OCR, reopen and 100/200 percent Qt scale'
    @{passed=$true;scope=$scope;results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified=$true
    $manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    foreach($artifact in $manifest.artifacts) { $artifact.verified=$true }
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
    Write-Output ('Verified reports: '+$run.Directory)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath
    $env:QT_SCALE_FACTOR=$previous.Scale;$env:QT_QPA_PLATFORM=$previous.Platform
    Restore-ProjectTemp $temporary
}
