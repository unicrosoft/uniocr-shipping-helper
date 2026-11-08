param([string]$Name = ('UniOCR-2.0-RC3-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')))
. (Join-Path $PSScriptRoot 'common.ps1')
if ($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$') { throw 'Use a simple release folder name.' }
$python = Get-ProjectPython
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
    Copy-Item -LiteralPath (Join-Path $AppRoot 'LICENSE.txt') -Destination $destination
    Copy-Item -LiteralPath (Join-Path $AppRoot 'README.txt') -Destination (Join-Path $destination '사용안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\RC-2.0-RC3-GUIDE.txt') -Destination (Join-Path $destination '배포안내.txt')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'licenses\third-party') -Destination (Join-Path $destination 'licenses') -Recurse
    $record = @{ Executable = (Join-Path $destination 'UniOCR.exe'); SHA256 = (Get-FileHash -LiteralPath (Join-Path $destination 'UniOCR.exe') -Algorithm SHA256).Hash; Verified = $false }
    $record | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $run.Directory 'build.json') -Encoding utf8
    Write-Output ('Built (run verify-exe.ps1 next): ' + $record.Executable)
} finally {
    $env:PYINSTALLER_CONFIG_DIR = $previousConfig
    Restore-ProjectTemp $previousTemp
    Pop-Location
}
