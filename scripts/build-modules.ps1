param([string]$Name = '',[ValidateSet('menu','ocr','shipping')][string[]]$Modules=@('menu','ocr','shipping'))
. (Join-Path $PSScriptRoot 'common.ps1')
if (-not $Name) { $Name='Workdori-modules-0.2.24-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff') }
if (-not $Modules.Count -or @($Modules | Select-Object -Unique).Count -ne $Modules.Count) { throw 'Choose distinct module modes.' }
if ($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$') { throw 'Use a simple release folder name.' }
$destination = Join-Path $ProjectRoot ('releases/' + $Name)
if (Test-Path -LiteralPath $destination) { throw 'Release folder already exists; use a new name.' }
New-Item -ItemType Directory -Path $destination | Out-Null
$python = Get-ProjectPython
$run = New-VerificationRun 'modules-build'
$previousTemp = Set-ProjectTemp ('modules-build-' + $run.Id)
$previousConfig = $env:PYINSTALLER_CONFIG_DIR
$previousMode = $env:UNI_MODULE_BUILD
Push-Location $AppRoot
try {
    & $python (Join-Path $PSScriptRoot 'check_environment.py') (Join-Path $run.Directory 'environment.json')
    if ($LASTEXITCODE -ne 0) { throw 'Environment/model validation failed.' }
    & $python (Join-Path $PSScriptRoot 'module_manifest.py') (Join-Path $destination 'source.json')
    if ($LASTEXITCODE -ne 0) { throw 'Source manifest failed.' }
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $ProjectRoot ('.local/pyinstaller-config/modules-' + $run.Id)
    $names = @{ menu='Workdori'; ocr='UniOCR-module'; shipping='ShippingHelper-module' }
    $products = @{ menu='업무돌이-0.2.24.exe'; ocr='UniOCR-모듈-0.2.24.exe'; shipping='출고도우미-3.49.exe' }
    $artifacts = @()
    foreach ($mode in $Modules) {
        $env:UNI_MODULE_BUILD = $mode
        & $python -m PyInstaller --noconfirm --clean --distpath $destination `
            --workpath (Join-Path $ProjectRoot ('.local/modules-builds/' + $run.Id + '/' + $mode)) `
            (Join-Path $AppRoot 'Modules.spec') `
            2>&1 | Tee-Object -FilePath (Join-Path $run.Directory ($mode+'-build.log'))
        if ($LASTEXITCODE -ne 0) { throw ('Module build failed: ' + $mode) }
        $source = Join-Path $destination ($names[$mode]+'.exe')
        $target = Join-Path $destination $products[$mode]
        Move-Item -LiteralPath $source -Destination $target
        $artifacts += @{ mode=$mode; file=$products[$mode]; sha256=(Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash; verified=$false }
    }
    Copy-Item -LiteralPath (Join-Path $AppRoot 'LICENSE.txt') -Destination $destination
    Copy-Item -LiteralPath (Join-Path $run.Directory 'environment.json') -Destination (Join-Path $destination 'environment.json')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'licenses/third-party') -Destination (Join-Path $destination 'licenses') -Recurse
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs/WORKDORI-MODULES-GUIDE.txt') -Destination (Join-Path $destination '사용안내.txt')
    @{ artifacts=$artifacts; build_run=$run.Directory; verified=$false } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $destination 'build.json') -Encoding utf8
    Write-Output ('Module EXEs built, not yet verified: ' + $destination)
} finally {
    Pop-Location
    $env:PYINSTALLER_CONFIG_DIR = $previousConfig
    $env:UNI_MODULE_BUILD = $previousMode
    Restore-ProjectTemp $previousTemp
}
