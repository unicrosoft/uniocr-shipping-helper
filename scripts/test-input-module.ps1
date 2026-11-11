. (Join-Path $PSScriptRoot 'common.ps1')
$python=Get-ProjectPython
$run=New-VerificationRun 'input-module'
& $python -m pytest -c (Join-Path $ProjectRoot 'modules/input/pytest.ini') `
    (Join-Path $ProjectRoot 'modules/input/tests') -q `
    ('--basetemp='+(Join-Path $run.Directory 'tmp')) ('--junitxml='+(Join-Path $run.Directory 'pytest.xml')) `
    2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
if($LASTEXITCODE -ne 0){throw 'Input checks failed.'}
Write-Output ('Input scenarios verified: '+$run.Directory)
