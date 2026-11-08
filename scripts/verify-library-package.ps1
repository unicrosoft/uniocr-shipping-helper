param([Parameter(Mandatory=$true)][string]$Bundle)
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$bundleRoot = (Resolve-Path -LiteralPath $Bundle).Path
$run = New-VerificationRun 'library-package'
$clean = Join-Path $ProjectRoot ('.local/library-package/'+$run.Id)
New-Item -ItemType Directory -Path $clean | Out-Null
$previousTemp = Set-ProjectTemp ('library-package-'+$run.Id)
$previous = @{ Path=$env:PYTHONPATH; Home=$env:PYTHONHOME; Models=$env:UNIOCR_TEST_MODELS }
try {
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    & $python -m venv (Join-Path $clean 'venv')
    if ($LASTEXITCODE -ne 0) { throw 'Clean library environment creation failed.' }
    $isolated = Join-Path $clean 'venv/Scripts/python.exe'
    $wheel = @(Get-ChildItem -LiteralPath $bundleRoot -Filter 'uniocr_local-*.whl')
    if ($wheel.Count -ne 1) { throw 'Expected one library wheel.' }
    & $isolated -m pip install --disable-pip-version-check --no-index --no-cache-dir `
        --find-links (Join-Path $bundleRoot 'wheelhouse') `
        -r (Join-Path $bundleRoot 'requirements-runtime-lock.txt') `
        -r (Join-Path $bundleRoot 'requirements-test-lock.txt') $wheel[0].FullName `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'install.log')
    if ($LASTEXITCODE -ne 0) { throw 'Offline library installation failed.' }
    & $isolated -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Isolated dependencies are inconsistent.' }
    & $isolated -c "import importlib.util,uniocr,sys; assert importlib.util.find_spec('PySide6') is None; assert importlib.util.find_spec('shiboken6') is None; assert importlib.util.find_spec('app') is None; assert sys.prefix!=sys.base_prefix; print(uniocr.__file__)" `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'import.log')
    if ($LASTEXITCODE -ne 0) { throw 'Wheel isolation or GUI dependency boundary failed.' }
    Copy-Item -LiteralPath (Join-Path $bundleRoot 'source/tests') -Destination (Join-Path $clean 'tests') -Recurse
    $config = Join-Path $clean 'pytest.ini'
    "[pytest]`naddopts = -p no:cacheprovider`n" | Set-Content -LiteralPath $config -Encoding utf8
    $env:UNIOCR_TEST_MODELS = Join-Path $bundleRoot 'models'
    & $isolated -m pytest -c $config (Join-Path $clean 'tests') -q `
        ('--basetemp='+ (Join-Path $run.Directory 'tmp')) ('--junitxml='+ (Join-Path $run.Directory 'pytest.xml')) `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
    if ($LASTEXITCODE -ne 0) { throw 'Installed wheel standalone tests failed.' }
    & $python (Join-Path $PSScriptRoot 'check_result.py') tests (Join-Path $run.Directory 'pytest.xml') (Join-Path $run.Directory 'summary.json')
    if ($LASTEXITCODE -ne 0) { throw 'Wheel test report failed.' }
    @{ Passed=$true; WheelSHA256=(Get-FileHash -LiteralPath $wheel[0].FullName -Algorithm SHA256).Hash;
       GuiInstalled=$false; OfflineInstall=$true; Python=$isolated; Bundle=$bundleRoot } |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $run.Directory 'installation.json') -Encoding utf8
    Write-Output ('Installed library verified: '+$run.Directory)
} finally {
    Restore-ProjectTemp $previousTemp
    $env:PYTHONPATH=$previous.Path; $env:PYTHONHOME=$previous.Home; $env:UNIOCR_TEST_MODELS=$previous.Models
}
