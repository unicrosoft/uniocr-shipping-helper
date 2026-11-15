param([string]$Name = '')
. (Join-Path $PSScriptRoot 'common.ps1')
if (-not $Name) { $Name='calendar-layout-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff') }
if ($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$') { throw 'Use a simple new verification name.' }
$output=Join-Path $ProjectRoot ('verification/'+$Name)
New-Item -ItemType Directory -Path $output -ErrorAction Stop | Out-Null
$python=Get-ProjectPython
$results=@()
foreach ($surface in @('controlled','native')) {
    foreach ($scale in @(1,2)) {
        $case=Join-Path $output ($surface+'-'+$scale)
        $info=[Diagnostics.ProcessStartInfo]::new()
        $info.FileName=$python;$info.UseShellExecute=$false;$info.CreateNoWindow=$true
        $info.WorkingDirectory=$ProjectRoot
        foreach ($key in @('QT_QPA_PLATFORM','QT_PLUGIN_PATH','QML2_IMPORT_PATH')) { $info.Environment.Remove($key) | Out-Null }
        if ($surface -eq 'controlled') { $info.Environment['QT_QPA_PLATFORM']='offscreen' }
        $info.Environment['QT_SCALE_FACTOR']=[string]$scale
        foreach ($argument in @((Join-Path $PSScriptRoot 'verify_calendar_layout.py'),'--output',$case,'--surface',$surface)) { $info.ArgumentList.Add($argument) }
        $process=[Diagnostics.Process]::Start($info);$watch=[Diagnostics.Stopwatch]::StartNew()
        while (-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 180) { }
        if (-not $process.HasExited) { $process.Kill($true);$process.WaitForExit();throw 'Owned synthetic layout process timed out; retained as incomplete.' }
        $process.Refresh()
        $report=Get-Content -LiteralPath (Join-Path $case 'result.json') -Raw | ConvertFrom-Json
        if ($report.business_database_used -or $report.personal_settings_used -or -not $report.product_ui_unchanged) { throw 'Synthetic data/UI preservation boundary failed.' }
        if (-not $report.requested_scale_applied -or $report.actual_qt_scale -ne $scale) { throw 'Actual Qt scale differs from requested scale; not a pass.' }
        $results+=@{surface=$surface;scale=$scale;exit_code=$process.ExitCode;status_counts=$report.status_counts;
            passed_executed_checks=$report.passed_executed_checks;all_applicable_passed=$report.all_applicable_passed;
            report=(Join-Path $case 'result.json')}
        Write-Output ($surface+' '+$scale+'x: '+($report.status_counts | ConvertTo-Json -Compress))
    }
}
$failures=@($results | Where-Object { $_.exit_code -ne 0 -or -not $_.passed_executed_checks }).Count
@{results=$results;failed_profiles=$failures;source_calendar_widgets_only=$true;new_exe_built=$false;
    constraints_and_not_run_are_passes=$false} | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath (Join-Path $output 'summary.json') -Encoding utf8
Write-Output ('Layout verification: '+$output)
if ($failures) { throw 'One or more executed profiles failed. See retained reports.' }
