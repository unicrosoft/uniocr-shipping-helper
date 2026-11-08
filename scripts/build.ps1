param([string]$Name = '')
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$productVersion = & $python -c 'import sys;sys.path.insert(0,sys.argv[1]);from product_version import VERSION;print(VERSION)' $AppRoot
if ($LASTEXITCODE -ne 0 -or $productVersion -notmatch '^\d+\.\d+$') { throw 'Product version could not be read.' }
if (-not $Name) { $Name='ShippingHelper-'+$productVersion+'-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff') }
if ($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$') { throw 'Use a simple release folder name.' }
$destination = Join-Path $ProjectRoot ('releases\' + $Name)
if (Test-Path -LiteralPath $destination) { throw 'Release folder already exists. Use a new -Name to preserve it.' }
$run = New-VerificationRun 'build'
$previousTemp = Set-ProjectTemp ('build-' + $run.Id)
$previousConfig = $env:PYINSTALLER_CONFIG_DIR
Push-Location $AppRoot
try {
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $ProjectRoot '.local\pyinstaller-cache'
    & $python (Join-Path $PSScriptRoot 'check_environment.py') (Join-Path $run.Directory 'environment.json')
    if ($LASTEXITCODE -ne 0) { throw 'Environment/model validation failed.' }
    & $python -m PyInstaller --noconfirm --clean --distpath $destination `
        --workpath (Join-Path $ProjectRoot ('.local\build\' + $run.Id)) (Join-Path $AppRoot 'UniOCR.spec') `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'build.log')
    if ($LASTEXITCODE -ne 0) { throw 'EXE build failed.' }
    # Product-facing filename only; keep the existing OCR spec and stable data/settings IDs.
    $productExe = Join-Path $destination ('출고도우미-'+$productVersion+'.exe')
    Move-Item -LiteralPath (Join-Path $destination 'UniOCR.exe') -Destination $productExe
    Copy-Item -LiteralPath (Join-Path $AppRoot 'LICENSE.txt') -Destination $destination
    Copy-Item -LiteralPath (Join-Path $AppRoot 'README.txt') -Destination (Join-Path $destination '사용안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\SHIPPING-3.0-GUIDE.txt') -Destination (Join-Path $destination '배포안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\REQUEST-REGISTRATION-GUIDE.txt') -Destination (Join-Path $destination '요청서등록안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\CLASSIFICATION-DICTIONARY-GUIDE.txt') -Destination (Join-Path $destination '분류사전안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\DISPATCH-PLANNING-GUIDE.txt') -Destination (Join-Path $destination '배차준비안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\DISPATCH-CALENDAR-GUIDE.txt') -Destination (Join-Path $destination '준비일일력안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\PREPARATION-FILTER-GUIDE.txt') -Destination (Join-Path $destination '배차준비필터안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\DAILY-WORKFLOW-GUIDE.txt') -Destination (Join-Path $destination '일력업무안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\CLASSIFICATION-3.1-GUIDE.txt') -Destination (Join-Path $destination '자동분류3.1안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\FORMS-3.2-GUIDE.txt') -Destination (Join-Path $destination '요청서분류3.2안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\WORKFLOW-3.3-GUIDE.txt') -Destination (Join-Path $destination '업무화면3.3안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\COMPACT-3.4-GUIDE.txt') -Destination (Join-Path $destination '간결한화면3.4안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\READABILITY-3.5-GUIDE.txt') -Destination (Join-Path $destination '업무가독성3.5안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\VISUAL-3.6-GUIDE.txt') -Destination (Join-Path $destination '시안정리3.6안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\ROWS-3.7-GUIDE.txt') -Destination (Join-Path $destination '행별등록3.7안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\ROW-FOCUS-3.8-GUIDE.txt') -Destination (Join-Path $destination '원본행강조3.8안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\DESTINATION-3.9-GUIDE.txt') -Destination (Join-Path $destination '하차지후보3.9안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\DESTINATION-DICTIONARY-3.10-GUIDE.txt') -Destination (Join-Path $destination '하차지사전3.10안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\OCR-LIVENESS-3.11-GUIDE.txt') -Destination (Join-Path $destination 'OCR대기3.11안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\PREVIEW-COPY-3.12-GUIDE.txt') -Destination (Join-Path $destination '부분복사3.12안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\SAMPLES-3.13-GUIDE.txt') -Destination (Join-Path $destination '요청서양식3.13안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\INFORMATION-3.14-GUIDE.txt') -Destination (Join-Path $destination '출고정보3.14안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\CHECKLIST-3.15-GUIDE.txt') -Destination (Join-Path $destination '체크리스트3.15안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\VISIT-3.16-GUIDE.txt') -Destination (Join-Path $destination '방문출고3.16안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\DATE-3.17-GUIDE.txt') -Destination (Join-Path $destination '방문날짜3.17안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\DATES25-3.18-GUIDE.txt') -Destination (Join-Path $destination '날짜재검증3.18안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\YEAR-3.19-GUIDE.txt') -Destination (Join-Path $destination '연도추정3.19안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\DATE-BASIS-3.20-GUIDE.txt') -Destination (Join-Path $destination '날짜근거3.20안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\WORKFLOW-PATCH-3.21-GUIDE.txt') -Destination (Join-Path $destination '업무흐름3.21안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\EDITOR-3.22-GUIDE.txt') -Destination (Join-Path $destination '출고수정3.22안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\REVIEW-3.23-GUIDE.txt') -Destination (Join-Path $destination 'OCR검수3.23안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\SORTING-3.24-GUIDE.txt') -Destination (Join-Path $destination '일력정렬3.24안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\INSTANCE-3.25-GUIDE.txt') -Destination (Join-Path $destination '중복실행검사3.25안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\REGIONAL-3.26-GUIDE.txt') -Destination (Join-Path $destination '지역배차3.26안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\TAB-3.27-GUIDE.txt') -Destination (Join-Path $destination '수정창Tab3.27안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\LOADING-3.28-GUIDE.txt') -Destination (Join-Path $destination '상차일정렬3.28안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\JL-3.29-GUIDE.txt') -Destination (Join-Path $destination '제이엘배차3.29안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\FOOTER-3.30-GUIDE.txt') -Destination (Join-Path $destination '하단상차정보3.30안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\PROOFS-3.31-GUIDE.txt') -Destination (Join-Path $destination '증빙첨부3.31안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\CRASH-3.32-GUIDE.txt') -Destination (Join-Path $destination '종료조사3.32안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\INQUIRY-3.33-GUIDE.txt') -Destination (Join-Path $destination '통합조회3.33안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\TRAY-3.34-GUIDE.txt') -Destination (Join-Path $destination '트레이검사3.34안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\LIFETIME-3.35-GUIDE.txt') -Destination (Join-Path $destination '검수창정리3.35안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'licenses\third-party') -Destination (Join-Path $destination 'licenses') -Recurse
    $record = @{ Executable = $productExe; SHA256 = (Get-FileHash -LiteralPath $productExe -Algorithm SHA256).Hash; Verified = $false }
    $record | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $run.Directory 'build.json') -Encoding utf8
    Write-Output ('Built (run verify-exe.ps1 next): ' + $record.Executable)
} finally {
    $env:PYINSTALLER_CONFIG_DIR = $previousConfig
    Restore-ProjectTemp $previousTemp
    Pop-Location
}
