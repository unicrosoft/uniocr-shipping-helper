param(
    [string]$PythonExe = 'python',
    [string]$Wheelhouse = '',
    [switch]$AllowPackageIndex
)
. (Join-Path $PSScriptRoot 'common.ps1')
$run = New-VerificationRun 'setup'
$previousTemp = Set-ProjectTemp ('setup-' + $run.Id)
Push-Location $ProjectRoot
try {
    & $PythonExe -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8, 'Use Python 3.12 x64'; print(sys.version)"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 x64 check failed.' }
    $environment = Join-Path $ProjectRoot '.venv'
    if (-not (Test-Path -LiteralPath $environment)) {
        & $PythonExe -m venv $environment
        if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
    }
    $python = Get-ProjectPython
    if (-not (Test-Path -LiteralPath (Join-Path $environment 'Lib\site-packages\pip'))) {
        & $python -m ensurepip --upgrade --default-pip
        if ($LASTEXITCODE -ne 0) { throw 'Bundled pip bootstrap failed.' }
    }
    $arguments = @('-m', 'pip', 'install', '--disable-pip-version-check', '--no-cache-dir',
                   '--report', (Join-Path $run.Directory 'install.json'),
                   '-r', (Join-Path $AppRoot 'requirements-lock.txt'))
    if (-not $AllowPackageIndex) {
        if (-not $Wheelhouse) { $Wheelhouse = Join-Path $ProjectRoot '.local\wheels' }
        if (-not (Test-Path -LiteralPath $Wheelhouse)) {
            throw 'Offline wheelhouse is missing. Supply -Wheelhouse, or explicitly select -AllowPackageIndex for development dependency downloads.'
        }
        $arguments += @('--no-index', '--find-links', (Resolve-Path -LiteralPath $Wheelhouse).Path)
    }
    & $python @arguments 2>&1 | Tee-Object -FilePath (Join-Path $run.Directory 'install.log')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependency consistency check failed.' }
    & $python (Join-Path $PSScriptRoot 'check_environment.py') (Join-Path $run.Directory 'environment.json')
    if ($LASTEXITCODE -ne 0) { throw 'Locked dependency/model check failed.' }
    Write-Output ('Setup verified: ' + $run.Directory)
} finally {
    Restore-ProjectTemp $previousTemp
    Pop-Location
}
