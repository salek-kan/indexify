param(
  [string]$Profile = "profiles/watec_wtc.json",
  [string]$LogFile = "logs/watcher.log"
)

$AppDir = Split-Path -Parent $PSScriptRoot
$LogDir = Split-Path -Parent (Join-Path $AppDir $LogFile)
if (-not (Test-Path $LogDir)) {
  New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

$FullLog = Join-Path $AppDir $LogFile
$ErrLog = Join-Path $AppDir "logs/watcher_err.log"
$Proc = Start-Process -FilePath "python" `
  -ArgumentList "watch.py", "run", "--profile", $Profile, "--continuous" `
  -WorkingDirectory $AppDir `
  -WindowStyle Hidden `
  -RedirectStandardOutput $FullLog `
  -RedirectStandardError $ErrLog `
  -PassThru

Write-Host "Started Indexify in background (PID=$($Proc.Id)) with profile $Profile"
Write-Host "Monitor logs: Get-Content -Path `"$FullLog`" -Wait"
Write-Host "Stop process: Stop-Process -Id $($Proc.Id)"
