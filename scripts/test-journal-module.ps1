. (Join-Path $PSScriptRoot 'common.ps1')
$run=New-VerificationRun 'journal-tests'
$python=Get-ProjectPython
Push-Location $ProjectRoot
try {
    & $python -m pytest -c modules/journal/pytest.ini modules/journal/tests --junitxml (Join-Path $run.Directory 'journal.xml') --basetemp (Join-Path $run.Directory 'journal-temp') -q
    if($LASTEXITCODE -ne 0){throw 'Notebook tests failed.'}
    & $python -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --junitxml (Join-Path $run.Directory 'runtime.xml') --basetemp (Join-Path $run.Directory 'runtime-temp') -q
    if($LASTEXITCODE -ne 0){throw 'Runtime regressions failed.'}
    Write-Output ('Notebook and runtime results: '+$run.Directory)
} finally { Pop-Location }
