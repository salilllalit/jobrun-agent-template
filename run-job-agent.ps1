param(
    [switch]$DryRun,
    [switch]$NoEmail,
    [int]$Limit = 0,
    [switch]$AllMatches,
    [string]$AllMatchesTab = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BundledPython = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

if (Test-Path $BundledPython) {
    $Python = $BundledPython
} else {
    $Python = "py"
}

$ArgsList = @("-m", "job_agent.main", "--config", "config/settings.json")
if ($DryRun) { $ArgsList += "--dry-run" }
if ($NoEmail) { $ArgsList += "--no-email" }
if ($Limit -gt 0) { $ArgsList += @("--limit", "$Limit") }
if ($AllMatches) { $ArgsList += "--write-all-matches" }
if ($AllMatchesTab) { $ArgsList += @("--all-matches-tab", "$AllMatchesTab") }

Push-Location $Root
try {
    & $Python @ArgsList
} finally {
    Pop-Location
}
