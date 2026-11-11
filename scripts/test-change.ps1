param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('ocr','shipping','ui','desktop','data','proof','all')][string]$Scope,
    [switch]$Full
)
. (Join-Path $PSScriptRoot 'common.ps1')
# Deliberately sequential: native keyboard/capture/clipboard checks share a desktop.
switch ($Scope) {
    proof {
        & (Join-Path $PSScriptRoot 'test-data-library.ps1')
        & (Join-Path $PSScriptRoot 'test-proof-module.ps1')
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module shipping
    }
    ocr {
        & (Join-Path $PSScriptRoot 'test-library.ps1')
        & (Join-Path $PSScriptRoot 'test-page-module.ps1') -Module ocr
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module ocr
    }
    shipping {
        & (Join-Path $PSScriptRoot 'test-page-module.ps1') -Module shipping
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module shipping
    }
    ui {
        & (Join-Path $PSScriptRoot 'test-ui-library.ps1')
        & (Join-Path $PSScriptRoot 'test-page-module.ps1') -Module all
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module ocr
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module shipping
    }
    desktop {
        & (Join-Path $PSScriptRoot 'test-desktop-library.ps1')
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module ocr
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module shipping
    }
    data {
        & (Join-Path $PSScriptRoot 'test-data-library.ps1')
        & (Join-Path $PSScriptRoot 'test-page-module.ps1') -Module shipping
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module shipping
    }
    all {
        & (Join-Path $PSScriptRoot 'test-library.ps1')
        & (Join-Path $PSScriptRoot 'test-data-library.ps1')
        & (Join-Path $PSScriptRoot 'test-ui-library.ps1')
        & (Join-Path $PSScriptRoot 'test-desktop-library.ps1')
        & (Join-Path $PSScriptRoot 'test-proof-module.ps1')
        & (Join-Path $PSScriptRoot 'test-page-module.ps1') -Module all
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module ocr
        & (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module shipping
    }
}
& (Join-Path $PSScriptRoot 'test-runtime-module.ps1') -Module menu
if ($Full) { & (Join-Path $PSScriptRoot 'test.ps1') }
Write-Output ('Change profile completed: ' + $Scope + ' -> actual menu assembly' + $(if ($Full) { ' -> full legacy regression' } else { '' }))
