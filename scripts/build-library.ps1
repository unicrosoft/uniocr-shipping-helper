param([string]$Name = '', [string]$Wheelhouse = '')
. (Join-Path $PSScriptRoot 'common.ps1')
$python = Get-ProjectPython
if (-not $Name) { $Name='UniOCR-library-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff') }
if ($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$') { throw 'Use a simple new release folder name.' }
$arguments=@((Join-Path $PSScriptRoot 'package_library.py'),'--destination',(Join-Path $ProjectRoot ('releases/'+$Name)))
if ($Wheelhouse) { $arguments+=@('--wheelhouse',$Wheelhouse) }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Offline library packaging failed; no existing release was overwritten.' }
