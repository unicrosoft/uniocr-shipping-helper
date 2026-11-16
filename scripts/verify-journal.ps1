param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$releaseRoot=(Resolve-Path -LiteralPath $Release).Path
$manifest=Get-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Raw | ConvertFrom-Json
$artifact=@($manifest.artifacts | Where-Object mode -eq 'menu')
if($artifact.Count -ne 1 -or $manifest.artifacts.Count -ne 1){throw 'This verifier expects the integrated-only notebook release.'}
$artifact=$artifact[0]
if([IO.Path]::GetFileName($artifact.file) -ne $artifact.file){throw 'Invalid executable name.'}
$exe=Join-Path $releaseRoot $artifact.file
if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $artifact.sha256){throw 'Executable differs from build manifest.'}
$run=New-VerificationRun 'journal-exe'
$results=@()
foreach($scale in @(1,2)) {
    $case=Join-Path $run.Directory ('scale-'+$scale)
    foreach($phase in @('create','reopen')) {
        $info=[Diagnostics.ProcessStartInfo]::new()
        $info.FileName=$exe;$info.UseShellExecute=$false;$info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Normal
        $info.Environment['PATH']="$env:SystemRoot\System32;$env:SystemRoot"
        foreach($key in @('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM')){$info.Environment.Remove($key) | Out-Null}
        $info.Environment['QT_SCALE_FACTOR']=[string]$scale
        foreach($key in @('LOCALAPPDATA','APPDATA','TEMP','TMP')) {
            $profile=Join-Path $run.Directory ('profiles/scale-'+$scale+'/'+$phase+'/'+$key)
            New-Item -ItemType Directory -Path $profile -Force | Out-Null
            $info.Environment[$key]=$profile
        }
        foreach($argument in @('--verify-journal',$case,'--journal-phase',$phase)){$info.ArgumentList.Add($argument)}
        $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
        while(-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 240){}
        if(-not $process.HasExited){$process.Kill();$process.WaitForExit();throw 'Owned notebook verification timed out.'}
        $process.Refresh()
        $report=Get-Content -LiteralPath (Join-Path $case ($phase+'.json')) -Raw | ConvertFrom-Json
        if($process.ExitCode -ne 0 -or -not $report.passed -or -not $report.frozen -or $report.business_database_used){throw ('Notebook workflow failed: '+$case+' '+$phase)}
        # faulthandler redirects Windows diagnostics to a separate file. Inspect
        # it only after process exit, including late teardown records.
        $nativeLog=Join-Path $case ($phase+'-native.log')
        $nativeCodes=@()
        $nativeMessages=@()
        if(Test-Path -LiteralPath $nativeLog) {
            $nativeText=[IO.File]::ReadAllText($nativeLog)
            $nativeMessages=@([regex]::Matches($nativeText,'(?m)^Windows fatal exception: .+$') |
                ForEach-Object {$_.Value.TrimEnd()} | Sort-Object -Unique)
            $nativeCodes=@([regex]::Matches($nativeText,'Windows fatal exception: code (0x[0-9a-fA-F]+)') |
                ForEach-Object {$_.Groups[1].Value.ToLowerInvariant()} | Sort-Object -Unique)
        }
        $results+=@{scale=$scale;phase=$phase;checks=$report.checks.Count;report=(Join-Path $case ($phase+'.json'));native_codes=$nativeCodes;native_messages=$nativeMessages;native_log=$nativeLog}
        Write-Output ('Qt'+$scale+' '+$phase+': '+$report.checks.Count+' checks passed')
        if($nativeMessages.Count){Write-Warning ('Windows native diagnostics retained: '+($nativeMessages -join '; '))}
    }
}
$scope='approved notebook toolbar and left-list/right-editor at 640px, fixed bottom actions, empty/32-record/long-body/dirty/real denied-save states; inline todo edit/cancel, CRUD, immediate completion, explicit delete/cancel, dirty-input protection, separate-process persistence; dark/light at Qt100/200; existing synthetic shipping unchanged and real local OCR; no native IME or physical mixed-DPI test'
$nativeClean=(@($results | Where-Object {$_.native_messages.Count -gt 0}).Count -eq 0)
@{passed=$true;passed_scope='Functional checks and exit status; native diagnostics reported separately';scope=$scope;native_diagnostics_clean=$nativeClean;results=$results} | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
$manifest.verified=$true;$artifact.verified=$true
$manifest | Add-Member -NotePropertyName verification_scope -NotePropertyValue $scope -Force
$manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
$manifest | Add-Member -NotePropertyName native_diagnostics_clean -NotePropertyValue $nativeClean -Force
$manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $releaseRoot 'build.json') -Encoding utf8
Write-Output ('Notebook EXE results: '+$run.Directory)
