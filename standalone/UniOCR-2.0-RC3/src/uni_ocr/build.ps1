$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    python -m PyInstaller --noconfirm --clean UniOCR.spec
    if ($LASTEXITCODE -ne 0) { throw 'EXE build failed' }
} finally { Pop-Location }
