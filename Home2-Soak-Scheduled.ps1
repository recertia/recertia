# Home2-Soak-Scheduled.ps1
# Minimal operator soak cadence. Safe to run daily or weekly.
# Does not declare GA. Only records a week when a metrics payload with live observations exists.

$ErrorActionPreference = "Stop"
$RepoRoot = "D:\recertia"
$LogDir   = Join-Path $RepoRoot "logs"
$LogFile  = Join-Path $LogDir "soak-scheduled.log"

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }

function Write-Log($msg) {
    $line = "{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $msg
    Add-Content -Path $LogFile -Value $line
    Write-Host $line
}

try {
    Set-Location $RepoRoot
    Write-Log "=== soak scheduled start ==="

    # Optional: fresh backup (uncomment if you want it every run)
    # $backup = Join-Path $RepoRoot "backups\scheduled-$(Get-Date -Format 'yyyyMMdd-HHmm').tar.gz"
    # & recertia backup --output $backup
    # Write-Log "backup written: $backup"

    # Look for a recent weekly-metrics.json (adjust path if your metrics land elsewhere)
    $metricsCandidates = @(
        (Join-Path $RepoRoot ".recertia\weekly-metrics.json"),
        (Join-Path $RepoRoot "metrics\weekly-metrics.json"),
        (Get-ChildItem -Path $RepoRoot -Recurse -Filter "weekly-metrics.json" -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending |
            Select-Object -First 1 -ExpandProperty FullName)
    ) | Where-Object { $_ -and (Test-Path $_) }

    if (-not $metricsCandidates) {
        Write-Log "no weekly-metrics.json found; skipping soak record"
        exit 0
    }

    $metrics = $metricsCandidates[0]
    Write-Log "recording from $metrics"
    & recertia soak record --metrics $metrics
    Write-Log "soak record finished"

    # Optional: show status with the known tabletop if it exists
    $tabletop = Join-Path $RepoRoot "tabletop-fresh.json"
    if (Test-Path $tabletop) {
        & recertia soak status --tabletop $tabletop | Out-File -FilePath (Join-Path $LogDir "soak-status-last.txt") -Encoding utf8
        Write-Log "status written to logs\soak-status-last.txt"
    }

    Write-Log "=== soak scheduled end (ok) ==="
    exit 0
}
catch {
    Write-Log "ERROR: $_"
    exit 1
}