. (Join-Path $PSScriptRoot 'common.ps1')
$python=Get-ProjectPython
$run=New-VerificationRun 'dashboard-module'
& $python -m pytest -c (Join-Path $ProjectRoot 'modules/dashboard/pytest.ini') `
    (Join-Path $ProjectRoot 'modules/dashboard/tests') -q `
    ('--basetemp='+(Join-Path $run.Directory 'tmp')) ('--junitxml='+(Join-Path $run.Directory 'pytest.xml')) `
    2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
if($LASTEXITCODE -ne 0){throw 'Dashboard checks failed.'}
Write-Output ('Dashboard scenarios verified: '+$run.Directory)
