param([ValidateSet('ocr','shipping','menu-contract','all')][string]$Module='all')
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$run = New-VerificationRun ('page-module-' + $Module)
$files = @{
    ocr=@('test_ocr_page.py')
    shipping=@('test_shipping_page.py')
    'menu-contract'=@('test_page_menu_contract.py')
    all=@('test_ocr_page.py','test_shipping_page.py','test_page_menu_contract.py')
}[$Module] | ForEach-Object { Join-Path $ProjectRoot ('modules/tests/' + $_) }
& $python -m pytest -c (Join-Path $ProjectRoot 'modules/pytest.ini') @files -q `
    ('--basetemp=' + (Join-Path $run.Directory 'tmp')) ('--junitxml=' + (Join-Path $run.Directory 'pytest.xml')) `
    2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'pytest.log')
if ($LASTEXITCODE -ne 0) { throw 'Page module checks failed.' }
& $python (Join-Path $PSScriptRoot 'check_result.py') tests (Join-Path $run.Directory 'pytest.xml') (Join-Path $run.Directory 'summary.json')
if ($LASTEXITCODE -ne 0) { throw 'Page module report validation failed.' }
Write-Output ('Page UI/workflow checks verified (full OCR/runtime assembly is separate): ' + $run.Directory)
