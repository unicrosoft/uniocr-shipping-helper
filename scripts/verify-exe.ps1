param([Parameter(Mandatory=$true)][string]$Exe)
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
$sourceExe = (Resolve-Path -LiteralPath $Exe).Path
$run = New-VerificationRun 'exe'
$isolated = Join-Path $ProjectRoot ('.local\standalone\' + $run.Id)
New-Item -ItemType Directory -Path $isolated -Force | Out-Null
$isolatedExe = Join-Path $isolated 'UniOCR.exe'
Copy-Item -LiteralPath $sourceExe -Destination $isolatedExe
$result = Join-Path $run.Directory 'result'
@{ SourceExe = $sourceExe; IsolatedExe = $isolatedExe; Result = $result;
   SHA256 = (Get-FileHash -LiteralPath $isolatedExe -Algorithm SHA256).Hash;
   Environment = 'Windows-only PATH; PYTHONHOME/PYTHONPATH removed' } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $run.Directory 'launch.json') -Encoding utf8
$previousPath = $env:PATH
$previousPythonHome = $env:PYTHONHOME
$previousPythonPath = $env:PYTHONPATH
Push-Location $isolated
try {
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    # Piping a Windows GUI executable waits for its exit and lets it show its
    # own test windows. Hidden startup would prevent shortcut verification.
    & $isolatedExe --verify $result | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Standalone EXE verification failed. See result\verification.json.' }
} finally {
    $env:PATH = $previousPath
    $env:PYTHONHOME = $previousPythonHome
    $env:PYTHONPATH = $previousPythonPath
    Pop-Location
}
& $python (Join-Path $PSScriptRoot 'check_result.py') exe (Join-Path $result 'verification.json') (Join-Path $run.Directory 'summary.json')
if ($LASTEXITCODE -ne 0) { throw 'EXE report validation failed.' }
Write-Output ('EXE verified: ' + $run.Directory)
