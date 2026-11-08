param([Parameter(Mandatory=$true)][string]$Bundle)
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$bundleRoot = (Resolve-Path -LiteralPath $Bundle).Path
$run = New-VerificationRun 'shared-library-package'
$clean = Join-Path $ProjectRoot ('.local/shared-library-package/' + $run.Id)
New-Item -ItemType Directory -Path $clean | Out-Null
$previousTemp = Set-ProjectTemp ('shared-library-package-' + $run.Id)
$previous = @{ Path=$env:PYTHONPATH; Home=$env:PYTHONHOME; Qt=$env:QT_QPA_PLATFORM }
try {
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    # These standalone widget tests use no native desktop or system clipboard.
    $env:QT_QPA_PLATFORM = 'offscreen'
    & $python -m venv (Join-Path $clean 'venv')
    if ($LASTEXITCODE -ne 0) { throw 'Clean environment creation failed.' }
    $isolated = Join-Path $clean 'venv/Scripts/python.exe'
    & $isolated -m pip install --disable-pip-version-check --no-index --no-cache-dir `
        --find-links (Join-Path $bundleRoot 'wheelhouse') 'uni-ui-local==0.1.0' 'uni-desktop-local==0.1.0' 'pytest==9.1.1'
    if ($LASTEXITCODE -ne 0) { throw 'Offline shared library installation failed.' }
    & $isolated -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Installed dependencies are inconsistent.' }
    & $isolated -c "import importlib.util,uni_ui,uni_desktop; assert all(importlib.util.find_spec(name) is None for name in ('app','ocr_runtime','shipping_app','uniocr','uni_data','rapidocr','onnxruntime')); print('Shared libraries installed without business modules, OCR engines or databases.')"
    if ($LASTEXITCODE -ne 0) { throw 'Shared library isolation failed.' }
    $config = Join-Path $clean 'installed-tests.ini'
    '[pytest]' | Set-Content -LiteralPath $config -Encoding utf8
    foreach ($part in @('uni-ui','uni-desktop')) {
        $tests = Join-Path $clean $part
        Copy-Item -LiteralPath (Join-Path $bundleRoot ($part+'/tests')) -Destination $tests -Recurse
        & $isolated -m pytest -c $config $tests -q `
            ('--basetemp=' + (Join-Path $run.Directory ($part+'-tmp'))) `
            ('--junitxml=' + (Join-Path $run.Directory ($part+'.xml'))) `
            2>&1 | Tee-Object -FilePath (Join-Path $run.Directory ($part+'.log'))
        if ($LASTEXITCODE -ne 0) { throw ('Installed library tests failed: ' + $part) }
        & $python (Join-Path $PSScriptRoot 'check_result.py') tests (Join-Path $run.Directory ($part+'.xml')) (Join-Path $run.Directory ($part+'-summary.json'))
        if ($LASTEXITCODE -ne 0) { throw 'Installed test report validation failed.' }
    }
    @{ passed=$true; offline=$true; feature_modules_installed=$false; native_desktop_test=$false;
       python=$isolated; bundle=$bundleRoot } | ConvertTo-Json |
        Set-Content -LiteralPath (Join-Path $run.Directory 'installation.json') -Encoding utf8
    Write-Output ('Installed shared libraries verified: ' + $run.Directory)
} finally {
    Restore-ProjectTemp $previousTemp
    $env:PYTHONPATH=$previous.Path; $env:PYTHONHOME=$previous.Home; $env:QT_QPA_PLATFORM=$previous.Qt
}
