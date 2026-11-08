. (Join-Path $PSScriptRoot 'common.ps1')
Push-Location $ProjectRoot
try {
    $python = Get-ProjectPython
    $run = New-VerificationRun 'tests'
    $xml = Join-Path $run.Directory 'pytest.xml'
    & $python -m pytest (Join-Path $AppRoot 'tests') -c (Join-Path $ProjectRoot 'pytest.ini') -q `
        ('--basetemp=' + (Join-Path $run.Directory 'tmp')) ('--junitxml=' + $xml) `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed. See the verification log.' }
    & $python (Join-Path $PSScriptRoot 'check_result.py') tests $xml (Join-Path $run.Directory 'summary.json')
    if ($LASTEXITCODE -ne 0) { throw 'Test report validation failed.' }
    & $python (Join-Path $PSScriptRoot 'feature_report.py') --junit $xml `
        --catalog (Join-Path $ProjectRoot 'docs\test-feature-catalog.json') `
        --output (Join-Path $run.Directory 'features')
    if ($LASTEXITCODE -ne 0) { throw 'Feature grouping failed. Review new or changed test classifications; original results are preserved.' }
    Write-Output ('Tests verified: ' + $run.Directory)
} finally { Pop-Location }
