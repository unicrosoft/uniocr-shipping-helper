$ErrorActionPreference='Stop'
$prototypeRoot=$PSScriptRoot
$projectRoot=(Resolve-Path -LiteralPath (Join-Path $prototypeRoot '../..')).Path
$python=Join-Path $projectRoot '.venv/Scripts/python.exe'
$output=Join-Path $prototypeRoot 'dist-preview'
if(Test-Path -LiteralPath $output) { throw 'This prototype output already exists. Preserve it and use a new prototype folder for a new build.' }
& $python -m PyInstaller --noconfirm --clean --distpath $output --workpath (Join-Path $prototypeRoot 'build/final') (Join-Path $prototypeRoot 'prototype.spec')
if($LASTEXITCODE -ne 0) { throw 'Prototype build failed.' }
$exe=Join-Path $output 'Workdori-UI-Prototype-01.exe'
$sources=@{}
foreach($name in @('workspace.py','capture.py','prototype.spec')) { $sources[$name]=(Get-FileHash -LiteralPath (Join-Path $prototypeRoot $name) -Algorithm SHA256).Hash }
@{prototype=$true;product_connected=$false;sha256=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash;sources=$sources;verified=$false} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $output 'prototype-build.json') -Encoding utf8
$notices=Join-Path $output 'licenses'
New-Item -ItemType Directory -Path $notices | Out-Null
Copy-Item -LiteralPath (Join-Path $projectRoot 'licenses/third-party/Python') -Destination $notices -Recurse
foreach($component in @('PySide6','PySide6_Essentials','shiboken6','pyinstaller')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot ('licenses/third-party/third-party/'+$component)) -Destination $notices -Recurse
}
Write-Output ('UI prototype built, not yet verified: '+$exe)
