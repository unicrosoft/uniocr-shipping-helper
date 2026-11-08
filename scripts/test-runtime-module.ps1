param([ValidateSet('ocr','shipping','menu','all')][string]$Module='all')
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$run = New-VerificationRun ('module-runtime-' + $Module)
$file = Join-Path $ProjectRoot 'modules/runtime/tests'
$filter = @{ ocr='ocr_module'; shipping='shipping_module'; menu='menu_integration'; all='' }[$Module]
[string[]]$selection = @($file)
if ($filter) { $selection += @('-m', $filter) }
& $python -m pytest -c (Join-Path $ProjectRoot 'modules/runtime/pytest.ini') `
    @selection -q `
    ('--basetemp=' + (Join-Path $run.Directory 'tmp')) ('--junitxml=' + (Join-Path $run.Directory 'pytest.xml')) `
    2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
if ($LASTEXITCODE -ne 0) { throw 'Actual module runtime checks failed.' }
& $python (Join-Path $PSScriptRoot 'check_result.py') tests (Join-Path $run.Directory 'pytest.xml') (Join-Path $run.Directory 'summary.json')
if ($LASTEXITCODE -ne 0) { throw 'Actual module runtime report validation failed.' }
Write-Output ('Actual module runtime verified: ' + $run.Directory)
