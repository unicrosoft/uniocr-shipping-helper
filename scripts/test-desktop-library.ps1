. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$run = New-VerificationRun 'desktop-library-tests'
$library = Join-Path $ProjectRoot 'libraries/uni-desktop'
& $python -m pytest -c (Join-Path $library 'pyproject.toml') (Join-Path $library 'tests') -q `
    ('--basetemp=' + (Join-Path $run.Directory 'tmp')) ('--junitxml=' + (Join-Path $run.Directory 'pytest.xml')) `
    2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
if ($LASTEXITCODE -ne 0) { throw 'Shared desktop standalone tests failed.' }
& $python (Join-Path $PSScriptRoot 'check_result.py') tests (Join-Path $run.Directory 'pytest.xml') (Join-Path $run.Directory 'summary.json')
if ($LASTEXITCODE -ne 0) { throw 'Shared desktop test report validation failed.' }
Write-Output ('Shared desktop verified: ' + $run.Directory)
