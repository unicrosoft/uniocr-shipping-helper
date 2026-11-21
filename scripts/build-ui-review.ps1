param([string]$Name='')
. (Join-Path $PSScriptRoot 'common.ps1')
if(-not $Name) { $Name='Workdori-UI-review-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff') }
if($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$') { throw 'Use a simple new release folder name.' }
$destination=Join-Path $ProjectRoot ('releases/'+$Name)
if(Test-Path -LiteralPath $destination) { throw 'Existing releases are preserved; choose a new name.' }
New-Item -ItemType Directory -Path $destination | Out-Null
$python=Get-ProjectPython
$run=New-VerificationRun 'ui-review-build'
$previousTemp=Set-ProjectTemp ('ui-review-'+$run.Id)
$previousConfig=$env:PYINSTALLER_CONFIG_DIR
try {
    $env:PYINSTALLER_CONFIG_DIR=Join-Path $ProjectRoot ('.local/pyinstaller-config/ui-review-'+$run.Id)
    & $python -m PyInstaller --noconfirm --clean --distpath $destination `
        --workpath (Join-Path $ProjectRoot ('.local/ui-review-builds/'+$run.Id)) `
        (Join-Path $ProjectRoot 'prototypes/workdori-ui-integrated/Preview.spec') `
        2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'build.log')
    if($LASTEXITCODE -ne 0) { throw 'UI review build failed.' }
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'prototypes/workdori-ui-integrated/사용안내.txt') -Destination $destination
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'libraries/uni-ui/src/uni_ui/design/resources/licenses') -Destination (Join-Path $destination 'licenses') -Recurse
    Copy-Item -LiteralPath (Join-Path $AppRoot 'LICENSE.txt') -Destination $destination
    $exe=Join-Path $destination 'Workdori-UI-Review.exe'
    @{file='Workdori-UI-Review.exe';sha256=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash;
      ui_only=$true;business_services=$false;verified=$false;build_run=$run.Directory} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $destination 'build.json') -Encoding utf8
    Write-Output ('UI review EXE built, not yet verified: '+$destination)
} finally {
    $env:PYINSTALLER_CONFIG_DIR=$previousConfig
    Restore-ProjectTemp $previousTemp
}
