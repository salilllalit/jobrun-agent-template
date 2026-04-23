param(
    [switch]$DryRun,
    [switch]$NoEmail,
    [int]$Limit = 0,
    [switch]$AllMatches,
    [string]$AllMatchesTab = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogDir = Join-Path $Root "logs"
$LogPath = Join-Path $LogDir "scheduled-run.log"
$Runner = Join-Path $Root "run-job-agent.ps1"

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}

try {
    $StartedAt = Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz"
    "[$StartedAt] Scheduled run starting" | Tee-Object -FilePath $LogPath -Append | Out-Null

    $RunnerParams = @{}
    if ($DryRun) { $RunnerParams["DryRun"] = $true }
    if ($NoEmail) { $RunnerParams["NoEmail"] = $true }
    if ($Limit -gt 0) { $RunnerParams["Limit"] = $Limit }
    if ($AllMatches) { $RunnerParams["AllMatches"] = $true }
    if ($AllMatchesTab) { $RunnerParams["AllMatchesTab"] = $AllMatchesTab }

    & $Runner @RunnerParams *>&1 | Tee-Object -FilePath $LogPath -Append
    exit $LASTEXITCODE
} catch {
    $_ | Out-String | Tee-Object -FilePath $LogPath -Append
    exit 1
}
