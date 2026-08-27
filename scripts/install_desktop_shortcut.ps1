# Create/update Desktop shortcut for VI Dub UI.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Launcher = Join-Path $Root "scripts\launch_webui.ps1"
$Icon = Join-Path $Root "assets\app.ico"
$Desktop = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $Desktop "VI Dub.lnk"

if (-not (Test-Path $Launcher)) {
    throw "Missing launcher: $Launcher"
}
if (-not (Test-Path $Icon)) {
    throw "Missing icon: $Icon"
}

$shell = New-Object -ComObject WScript.Shell
$sc = $shell.CreateShortcut($ShortcutPath)
$sc.TargetPath = "powershell.exe"
$sc.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Launcher`""
$sc.WorkingDirectory = $Root
$sc.IconLocation = "$Icon,0"
$sc.Description = "Dich video Trung -> Viet (UI local 127.0.0.1:8765)"
$sc.Save()

Write-Host "Desktop shortcut created: $ShortcutPath"
