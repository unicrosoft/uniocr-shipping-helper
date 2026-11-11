. (Join-Path $PSScriptRoot 'common.ps1')
$python=Get-ProjectPython
$run=New-VerificationRun 'backup-module'
& $python -m pytest -c (Join-Path $ProjectRoot 'modules/backups/pytest.ini') `
    (Join-Path $ProjectRoot 'modules/backups/tests') -q `
    ('--basetemp='+(Join-Path $run.Directory 'tmp')) ('--junitxml='+(Join-Path $run.Directory 'pytest.xml')) `
    2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
if($LASTEXITCODE -ne 0){throw 'Backup/completion checks failed.'}
Write-Output ('Backup/completion scenarios verified: '+$run.Directory)
