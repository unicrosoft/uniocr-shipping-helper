param([string]$ModelRoot = '')
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$run = New-VerificationRun 'library-tests'
$library = Join-Path $ProjectRoot 'libraries/uniocr'
if (-not $ModelRoot) { $ModelRoot = Join-Path $AppRoot 'models' }
$previousModels = $env:UNIOCR_TEST_MODELS
$previousPath = $env:PYTHONPATH
try {
    $env:UNIOCR_TEST_MODELS = (Resolve-Path -LiteralPath $ModelRoot).Path
    $env:PYTHONPATH = Join-Path $library 'src'
    & $python -m pytest -c (Join-Path $library 'pyproject.toml') (Join-Path $library 'tests') -q `
        ('--basetemp='+ (Join-Path $run.Directory 'tmp')) ('--junitxml='+ (Join-Path $run.Directory 'pytest.xml')) `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
    if ($LASTEXITCODE -ne 0) { throw 'Independent library tests failed.' }
    & $python (Join-Path $PSScriptRoot 'check_result.py') tests (Join-Path $run.Directory 'pytest.xml') (Join-Path $run.Directory 'summary.json')
    if ($LASTEXITCODE -ne 0) { throw 'Independent library result validation failed.' }
    Write-Output ('Library tests verified: '+$run.Directory)
} finally {
    $env:UNIOCR_TEST_MODELS=$previousModels
    $env:PYTHONPATH=$previousPath
}
