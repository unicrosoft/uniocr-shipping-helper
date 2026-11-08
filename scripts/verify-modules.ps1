param([Parameter(Mandatory=$true)][string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$folder = (Resolve-Path -LiteralPath $Release).Path
$manifest = Get-Content -LiteralPath (Join-Path $folder 'build.json') -Raw | ConvertFrom-Json
$run = New-VerificationRun 'modules-exe'
$previousTemp = Set-ProjectTemp ('modules-exe-' + $run.Id)
$previousScale = $env:QT_SCALE_FACTOR
try {
    $results = @()
    foreach ($scale in @(1,2)) {
        $env:QT_SCALE_FACTOR = [string]$scale
        foreach ($artifact in $manifest.artifacts) {
            if ($artifact.mode -notin @('menu','ocr','shipping')) { throw 'Unknown module in build manifest.' }
            if ([IO.Path]::GetFileName($artifact.file) -ne $artifact.file) { throw 'Invalid executable filename.' }
            $executable = Join-Path $folder $artifact.file
            if ((Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash -ne $artifact.sha256) { throw 'EXE differs from build manifest.' }
            $destination = Join-Path $run.Directory ($artifact.mode+'-scale-'+$scale)
            # Exact paths and argument arrays; no shell command string construction.
            $arguments = @('--verify-module', $destination)
            $info = [Diagnostics.ProcessStartInfo]::new()
            $info.FileName = $executable
            $info.UseShellExecute = $false
            $info.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
            foreach ($argument in $arguments) { $info.ArgumentList.Add([string]$argument) }
            $process = [Diagnostics.Process]::Start($info)
            $watch = [Diagnostics.Stopwatch]::StartNew()
            while (-not $process.WaitForExit(1000) -and $watch.Elapsed.TotalSeconds -lt 120) { }
            if (-not $process.HasExited) {
                $process.Kill()
                $process.WaitForExit()
                throw ('Module probe timed out: ' + $artifact.mode)
            }
            $process.Refresh()
            if ($process.ExitCode -ne 0) { throw ('Module probe failed: ' + $destination) }
            $report = Get-Content -LiteralPath (Join-Path $destination 'result.json') -Raw | ConvertFrom-Json
            if (-not $report.passed -or -not $report.frozen -or $report.business_database_used) { throw 'Probe result is not a verified isolated EXE run.' }
            $results += @{ mode=$artifact.mode; scale=$scale; checks=$report.checks.Count; report=(Join-Path $destination 'result.json') }
            Write-Output ($artifact.mode+' EXE '+$scale+'x: '+$report.checks.Count+' checks passed')
        }
    }
    @{ passed=$true; results=$results } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $run.Directory 'summary.json') -Encoding utf8
    $manifest.verified = $true
    foreach ($artifact in $manifest.artifacts) { $artifact.verified = $true }
    $manifest | Add-Member -NotePropertyName verification_run -NotePropertyValue $run.Directory -Force
    $manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $folder 'build.json') -Encoding utf8
    Write-Output ('Module EXEs verified: ' + $folder)
} finally {
    $env:QT_SCALE_FACTOR = $previousScale
    Restore-ProjectTemp $previousTemp
}
