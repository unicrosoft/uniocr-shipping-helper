param([string]$Name = 'UniOCR-2.0-RC3')
. (Join-Path $PSScriptRoot 'common.ps1')
if ($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$') { throw 'Use a simple release folder name.' }
$python=Get-ProjectPython
$StandaloneRoot=Join-Path $ProjectRoot 'standalone\UniOCR-2.0-RC3'
$AppRoot=Join-Path $StandaloneRoot 'src\uni_ocr'
$destination=Join-Path $ProjectRoot ('releases\'+$Name)
if (Test-Path -LiteralPath $destination) { throw 'Release folder already exists. Preserve it and choose a new name.' }
$run=New-VerificationRun 'build-uniocr'
$previousTemp=Set-ProjectTemp ('build-uniocr-'+$run.Id)
$previousConfig=$env:PYINSTALLER_CONFIG_DIR
Push-Location $AppRoot
try {
    $env:PYINSTALLER_CONFIG_DIR=Join-Path $ProjectRoot '.local\pyinstaller-cache'
    & $python (Join-Path $StandaloneRoot 'scripts\check_environment.py') (Join-Path $run.Directory 'environment.json')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency/model verification failed.' }
    & $python -m PyInstaller --noconfirm --clean --distpath $destination `
        --workpath (Join-Path $ProjectRoot ('.local\build\'+$run.Id)) (Join-Path $AppRoot 'UniOCR.spec') `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'build.log')
    if ($LASTEXITCODE -ne 0) { throw 'Standalone UniOCR build failed.' }
    Copy-Item -LiteralPath (Join-Path $AppRoot 'LICENSE.txt') -Destination $destination
    Copy-Item -LiteralPath (Join-Path $AppRoot 'README.txt') -Destination (Join-Path $destination '사용안내.txt')
    Copy-Item -LiteralPath (Join-Path $StandaloneRoot 'docs\RC-2.0-RC3-GUIDE.txt') -Destination (Join-Path $destination '배포안내.txt')
    Copy-Item -LiteralPath (Join-Path $StandaloneRoot 'licenses\third-party') -Destination (Join-Path $destination 'licenses') -Recurse
    $exe=Join-Path $destination 'UniOCR.exe'
    @{Executable=$exe;SHA256=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash;Verified=$false;Source=$AppRoot} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $run.Directory 'build.json') -Encoding utf8
    Write-Output ('Built standalone RC3: '+$exe)
} finally {
    $env:PYINSTALLER_CONFIG_DIR=$previousConfig
    Restore-ProjectTemp $previousTemp
    Pop-Location
}
