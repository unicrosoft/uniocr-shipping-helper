param([ValidateSet(1,2)][int[]]$Scales=@(1,2))
. (Join-Path $PSScriptRoot 'common.ps1')
if ($env:OS -ne 'Windows_NT') { throw 'Native capture verification requires Windows.' }
if (@($Scales | Select-Object -Unique).Count -ne $Scales.Count) { throw 'Choose distinct Qt scales.' }
$python=Get-ProjectPython
$run=New-VerificationRun 'native-capture-runtime'
$keys=@('LOCALAPPDATA','APPDATA','TEMP','TMP','QT_QPA_PLATFORM','QT_SCALE_FACTOR')
$previous=@{}
foreach($key in $keys) { $previous[$key]=[Environment]::GetEnvironmentVariable($key,'Process') }
try {
    foreach($key in @('LOCALAPPDATA','APPDATA','TEMP','TMP')) {
        $folder=Join-Path $run.Directory ('profile/'+$key)
        New-Item -ItemType Directory -Path $folder -Force | Out-Null
        Set-Item -LiteralPath ('Env:'+$key) -Value $folder
    }
    # This test uses an actual Windows monitor, cursor and fixture pixels.
    # Never run it on the virtual QScreen supplied by Qt offscreen.
    $env:QT_QPA_PLATFORM='windows'
    $results=@()
    foreach($scale in $Scales) {
        $env:QT_SCALE_FACTOR=[string]$scale
        $folder=Join-Path $run.Directory ('scale-'+$scale)
        New-Item -ItemType Directory -Path $folder | Out-Null
        $xml=Join-Path $folder 'pytest.xml'
        & $python -m pytest -c (Join-Path $ProjectRoot 'modules/runtime/pytest.ini') `
            (Join-Path $ProjectRoot 'modules/runtime/tests/test_actual_modules.py::test_menu_capture_cancel_and_native_pixels_keep_shipping_data') `
            -q -rs ('--basetemp='+ (Join-Path $folder 'tmp')) ('--junitxml='+$xml) `
            2>&1 | Tee-Object -FilePath (Join-Path $folder 'pytest.log')
        if($LASTEXITCODE -ne 0) { throw ('Native capture failed: '+$folder) }
        [xml]$report=Get-Content -LiteralPath $xml -Raw
        $cases=@($report.SelectNodes('//testcase'))
        if($cases.Count -ne 1 -or @($report.SelectNodes('//failure|//error|//skipped')).Count -ne 0) {
            throw ('Native capture was incomplete or skipped: '+$folder)
        }
        $platform=$report.SelectSingleNode('//property[@name="qt_platform"]').GetAttribute('value')
        $dpr=$report.SelectSingleNode('//property[@name="actual_dpr"]').GetAttribute('value')
        if($platform -ne 'windows' -or [double]$dpr -le 0) { throw 'Actual Windows Qt evidence missing.' }
        $results+=@{qt_scale=$scale;actual_dpr=$dpr;platform=$platform;tests=1;skipped=0;passed=$true;report=$xml}
    }
    @{passed=$true;results=$results;business_database_used=$false;scope='Existing capture assertions unchanged: synthetic physical pixels, drag, OCR, clipboard, cancel and original shipping preservation. No security or Windows display setting changes.'} |
        ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    Write-Output ('Native capture verified without skips: '+$run.Directory)
} finally {
    foreach($key in $keys) { [Environment]::SetEnvironmentVariable($key,$previous[$key],'Process') }
}
