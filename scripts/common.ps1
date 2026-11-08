$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$AppRoot = Join-Path $ProjectRoot 'src\uni_ocr'

function Get-ProjectPython {
    $python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Project Python is missing. Run scripts\setup.ps1 first.'
    }
    return $python
}

function New-VerificationRun([string]$Kind) {
    $id = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $directory = Join-Path $ProjectRoot ('verification\' + $Kind + '-' + $id)
    New-Item -ItemType Directory -Path $directory | Out-Null
    return @{ Id = $id; Directory = $directory }
}

function Set-ProjectTemp([string]$Id) {
    $previous = @{ Temp = $env:TEMP; Tmp = $env:TMP }
    $directory = Join-Path $ProjectRoot ('.local\temp\' + $Id)
    New-Item -ItemType Directory -Path $directory -Force | Out-Null
    $env:TEMP = $directory
    $env:TMP = $directory
    return $previous
}

function Restore-ProjectTemp([hashtable]$Previous) {
    $env:TEMP = $Previous.Temp
    $env:TMP = $Previous.Tmp
}
