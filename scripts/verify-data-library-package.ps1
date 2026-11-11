param([Parameter(Mandatory=$true)][string]$Bundle)
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$bundleRoot = (Resolve-Path -LiteralPath $Bundle).Path
$run = New-VerificationRun 'data-library-package'
$clean = Join-Path $ProjectRoot ('.local/data-library-package/' + $run.Id)
New-Item -ItemType Directory -Path $clean | Out-Null
$previousTemp = Set-ProjectTemp ('data-library-package-' + $run.Id)
$previous = @{ Path=$env:PYTHONPATH; Home=$env:PYTHONHOME }
try {
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    & $python -m venv (Join-Path $clean 'venv')
    if ($LASTEXITCODE -ne 0) { throw 'Clean environment creation failed.' }
    $isolated = Join-Path $clean 'venv/Scripts/python.exe'
    $wheel = @(Get-ChildItem -LiteralPath $bundleRoot -Filter 'uni_data_local-*.whl')
    if ($wheel.Count -ne 1) { throw 'Expected one data library wheel.' }
    Copy-Item -LiteralPath (Join-Path $bundleRoot 'source/tests') -Destination (Join-Path $clean 'tests') -Recurse
    Copy-Item -LiteralPath (Join-Path $bundleRoot 'installed-tests.ini') -Destination $clean
    $config = Join-Path $clean 'installed-tests.ini'
    & $isolated -m pip install --disable-pip-version-check --no-index --no-cache-dir --find-links (Join-Path $bundleRoot 'wheelhouse') `
        -r (Join-Path $bundleRoot 'requirements-test-lock.txt') $wheel[0].FullName
    if ($LASTEXITCODE -ne 0) { throw 'Base-only offline installation failed.' }
    & $isolated -c "import importlib.util,uni_data; from uni_data.sqlite import inspect; assert importlib.util.find_spec('uniocr') is None; assert importlib.util.find_spec('PySide6') is None; print('Common SQLite package: no OCR or GUI installed')"
    if ($LASTEXITCODE -ne 0) { throw 'Core dependency boundary failed.' }
    & $isolated -m pytest -c $config (Join-Path $clean 'tests/test_sqlite.py') -q `
        ('--basetemp=' + (Join-Path $run.Directory 'core-tmp')) ('--junitxml=' + (Join-Path $run.Directory 'core.xml'))
    if ($LASTEXITCODE -ne 0) { throw 'Core-only tests failed.' }
    & $isolated -m pip install --disable-pip-version-check --no-index --no-cache-dir --find-links (Join-Path $bundleRoot 'wheelhouse') `
        -r (Join-Path $bundleRoot 'requirements-runtime-lock.txt') 'uni-data-local[shipping]==0.2.1'
    if ($LASTEXITCODE -ne 0) { throw 'Shipping extra offline installation failed.' }
    & $isolated -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Installed dependencies are inconsistent.' }
    & $isolated -c "import importlib.util,sys,uni_data; from uni_data import Database; assert importlib.util.find_spec('PySide6') is None; assert importlib.util.find_spec('app') is None; assert 'onnxruntime' not in sys.modules; print(uni_data.__file__)"
    if ($LASTEXITCODE -ne 0) { throw 'Installed shipping library isolation failed.' }
    & $isolated -m pytest -c $config (Join-Path $clean 'tests') -q `
        ('--basetemp=' + (Join-Path $run.Directory 'shipping-tmp')) ('--junitxml=' + (Join-Path $run.Directory 'pytest.xml')) `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
    if ($LASTEXITCODE -ne 0) { throw 'Installed library tests failed.' }
    foreach ($name in @('core','pytest')) {
        & $python (Join-Path $PSScriptRoot 'check_result.py') tests (Join-Path $run.Directory ($name+'.xml')) (Join-Path $run.Directory ($name+'-summary.json'))
        if ($LASTEXITCODE -ne 0) { throw 'Report validation failed.' }
    }
    @{ Passed=$true; OfflineInstall=$true; GuiInstalled=$false; ModelsPresent=$false;
       WheelSHA256=(Get-FileHash -LiteralPath $wheel[0].FullName -Algorithm SHA256).Hash; Python=$isolated } |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $run.Directory 'installation.json') -Encoding utf8
    Write-Output ('Installed data library verified: ' + $run.Directory)
} finally {
    Restore-ProjectTemp $previousTemp
    $env:PYTHONPATH=$previous.Path; $env:PYTHONHOME=$previous.Home
}
