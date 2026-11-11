. (Join-Path $PSScriptRoot 'common.ps1')
$python=Get-ProjectPython
$run=New-VerificationRun 'proof-module'
& $python -m pytest -c (Join-Path $ProjectRoot 'modules/proofs/pytest.ini') `
    (Join-Path $ProjectRoot 'modules/proofs/tests') -q `
    ('--basetemp='+(Join-Path $run.Directory 'tmp')) ('--junitxml='+(Join-Path $run.Directory 'pytest.xml')) `
    2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
if ($LASTEXITCODE -ne 0) { throw 'Independent proof module checks failed.' }
& $python (Join-Path $PSScriptRoot 'check_result.py') tests (Join-Path $run.Directory 'pytest.xml') (Join-Path $run.Directory 'summary.json')
if ($LASTEXITCODE -ne 0) { throw 'Proof report validation failed.' }
& $python (Join-Path $PSScriptRoot 'feature_report.py') --junit (Join-Path $run.Directory 'pytest.xml') `
    --catalog (Join-Path $ProjectRoot 'docs/proof-test-feature-catalog.json') --output (Join-Path $run.Directory 'features')
if ($LASTEXITCODE -ne 0) { throw 'Proof feature grouping failed; original results are preserved.' }
Write-Output ('Independent proof module verified: '+$run.Directory)
