param(
    [string]$Destination = ""
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DataDir = Join-Path $ProjectRoot "data"

if (-not (Test-Path $DataDir)) {
    Write-Error "Data directory not found at $DataDir"
    exit 1
}

if ([string]::IsNullOrWhiteSpace($Destination)) {
    $Destination = Join-Path $ProjectRoot "backups"
}

$Timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$BackupFolder = Join-Path $Destination "genesis_backup_$Timestamp"

New-Item -ItemType Directory -Path $BackupFolder -Force | Out-Null
Copy-Item -Path (Join-Path $DataDir "*") -Destination $BackupFolder -Recurse -Force

Write-Host "Backup created successfully at: $BackupFolder" -ForegroundColor Green
