param([Parameter(Mandatory=$true)][string]$Release,[Parameter(Mandatory=$true)][string]$Config)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$profile=(Resolve-Path -LiteralPath $Config).Path
$profileRoot=Split-Path -Parent $profile
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
$run=New-VerificationRun 'proof-flow-exe'
$previous=@{Path=$env:PATH;Home=$env:PYTHONHOME;PythonPath=$env:PYTHONPATH;Scale=$env:QT_SCALE_FACTOR}
$temporary=Set-ProjectTemp ('proof-flow-exe-'+$run.Id)
try {
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    $results=@()
    foreach($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR=[string]$scale
        foreach($artifact in $manifest.artifacts) {
            if($artifact.mode -notin @('menu','shipping')) { throw 'This verifier covers only the shipping proof flow.' }
            if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
            $exe=Join-Path $releaseRoot $artifact.file
            if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'EXE differs from build manifest.' }
            $before=@(Get-ChildItem -LiteralPath $profileRoot -Directory -Filter 'proof-flow-*' | Select-Object -ExpandProperty FullName)
            $info=[Diagnostics.ProcessStartInfo]::new();$info.FileName=$exe;$info.UseShellExecute=$false
            $info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Hidden
            $info.ArgumentList.Add('--verify-proof-flow');$info.ArgumentList.Add($profile)
            $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
            while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 120) { }
            if(-not $process.HasExited) { $process.Kill();$process.WaitForExit();throw 'The owned proof probe timed out.' }
            $process.Refresh()
            $created=@(Get-ChildItem -LiteralPath $profileRoot -Directory -Filter 'proof-flow-*' | Where-Object {$_.FullName -notin $before})
            if($created.Count -ne 1) { throw 'Expected exactly one isolated proof result.' }
            $result=Get-Content -LiteralPath (Join-Path $created[0].FullName 'result.json') -Raw | ConvertFrom-Json
            $copy=Join-Path $run.Directory ($artifact.mode+'-scale-'+$scale+'.json')
            $result | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $copy -Encoding utf8
            if($process.ExitCode -ne 0 -or -not $result.passed -or -not $result.frozen -or $result.business_database_opened `
                -or -not $result.sample_unchanged -or -not $result.temporary_database_removed -or $result.library_suites_run) {
                throw ('Proof-flow EXE verification failed; preserved report: '+$copy)
            }
            $results+=@{mode=$artifact.mode;scale=$scale;checks=$result.checks.Count;report=$copy}
            Write-Output ($artifact.mode+' EXE '+$scale+'x proof flow: '+$result.checks.Count+' checks passed')
        }
    }
    @{passed=$true;scope='proof flow only';results=$results} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified=$true
    $manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue 'proof flow only' -Force
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    foreach($artifact in $manifest.artifacts) {$artifact.verified=$true}
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
    Write-Output ('Proof flow verified: '+$run.Directory)
} finally {
    $env:PATH=$previous.Path;$env:PYTHONHOME=$previous.Home;$env:PYTHONPATH=$previous.PythonPath;$env:QT_SCALE_FACTOR=$previous.Scale
    Restore-ProjectTemp $temporary
}
