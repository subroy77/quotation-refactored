#Requires -Version 5.1
<#
.SYNOPSIS
    Installs the unattended Supply Catalog Sync Daemon Windows Scheduled Task (gMSA, --mode supply).
.DESCRIPTION
    Zero-brand hardened installer configuring a non-interactive Task Scheduler job executing
    `platform_sync.py --mode supply` under a Group Managed Service Account (gMSA).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$WatchDir,

    [Parameter(Mandatory = $true)]
    [string]$GatewayBaseUrl,

    [Parameter(Mandatory = $true)]
    [string]$GmsaAccount,

    [string]$PythonExe = "C:\Program Files\Python312\python.exe",
    [string]$TaskName = "QuotationPlatform-SupplyCatalogSyncDaemon"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$CliPath = Join-Path $ScriptDir "platform_sync.py"
if (-not (Test-Path -LiteralPath $CliPath)) {
    throw "Missing standalone CLI script at $CliPath"
}
if (-not (Test-Path -LiteralPath $WatchDir)) {
    throw "WatchDir does not exist: $WatchDir"
}
# A trailing backslash would escape the closing quote of the task argument ("C:\Sync\" is read
# as C:\Sync" plus the rest of the line), so it is removed. A bare drive root is rejected,
# because it needs its trailing backslash and so cannot be quoted safely.
$WatchDir = $WatchDir.TrimEnd('\', '/')
if ($WatchDir -match '^[A-Za-z]:$') {
    throw "WatchDir must be a folder, not a drive root: $WatchDir\"
}

& $PythonExe $CliPath --mode supply --watch-dir $WatchDir --base-url $GatewayBaseUrl --init-plane-lock --test-connection --dry-run
if ($LASTEXITCODE -ne 0) {
    throw "Plane-lock / dry-run preflight failed with exit code $LASTEXITCODE"
}

$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$CliPath`" --mode supply --watch-dir `"$WatchDir`" --base-url `"$GatewayBaseUrl`""
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$Principal = New-ScheduledTaskPrincipal -UserId $GmsaAccount -LogonType Password -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
Write-Host "Registered $TaskName under gMSA $GmsaAccount watching $WatchDir (--mode supply)."
