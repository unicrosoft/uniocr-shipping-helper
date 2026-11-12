param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
$run=New-VerificationRun 'jl-review-exe'
$previous=@{Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Scale=$env:QT_SCALE_FACTOR;Platform=$env:QT_QPA_PLATFORM}
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')) { Remove-Item ('Env:'+$key) -ErrorAction SilentlyContinue }
    $results=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        foreach($artifact in $manifest.artifacts) {
            if($artifact.mode -notin @('menu','shipping')) { throw 'JL review verification supports shipping and menu only.' }
            if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
            $exe=Join-Path $releaseRoot $artifact.file
            if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'EXE differs from manifest.' }
            $case=Join-Path $run.Directory ($artifact.mode+'-scale-'+$scale)
            $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false;$info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Hidden
            $info.ArgumentList.Add('--verify-jl-review');$info.ArgumentList.Add($case)
            $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
            while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
            if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'Owned JL verifier timed out.' }
            $process.Refresh();$reportPath=Join-Path $case 'result.json'
            $report=Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
            if($process.ExitCode -ne 0 -or -not $report.passed -or -not $report.frozen -or $report.business_database_used) { throw ('JL review verification failed: '+$reportPath) }
            $results+=@{mode=$artifact.mode;scale=$scale;checks=$report.checks.Count;report=$reportPath}
            Write-Output ($artifact.mode+' EXE '+$scale+'x: '+$report.checks.Count+' JL review checks passed')
        }
    }
    $scope='JL request review, independent generated/manual persistence, historical fares, explicit selection, native clipboard receipt, backup/reopen, Qt 100/200 percent'
    @{passed=$true;scope=$scope;results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified=$true
    $manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    foreach($artifact in $manifest.artifacts) { $artifact.verified=$true }
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
    Write-Output ('JL review reports: '+$run.Directory)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath
    $env:QT_SCALE_FACTOR=$previous.Scale;$env:QT_QPA_PLATFORM=$previous.Platform
}
