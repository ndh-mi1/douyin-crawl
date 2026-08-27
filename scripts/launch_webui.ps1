# Launch local VI Dub web UI (127.0.0.1:8765).
$ErrorActionPreference = "Stop"

function Show-Error([string]$Message) {
    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction SilentlyContinue | Out-Null
        [System.Windows.Forms.MessageBox]::Show($Message, "VI Dub", "OK", "Error") | Out-Null
    } catch {
        Write-Host $Message
    }
}

$Root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path (Join-Path $Root "webui.py"))) {
    $Root = "D:\project\douyin"
}
Set-Location $Root

# Load gitignored secrets (GEMINI_API_KEY, …)
$secretsFile = Join-Path $Root "temp\local_secrets.env"
if (Test-Path $secretsFile) {
    Get-Content $secretsFile -Encoding UTF8 | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            $name = $parts[0].Trim()
            $val = $parts[1].Trim()
            if ($name) {
                $existing = [Environment]::GetEnvironmentVariable($name, 'Process')
                if (-not $existing) {
                    Set-Item -Path "Env:$name" -Value $val
                }
            }
        }
    }
}

$BaseUrl = "http://127.0.0.1:8765"
$Url = "$BaseUrl/#/pc-setup/daily"
$Health = "$BaseUrl/api/health"
$Library = "$BaseUrl/api/library"
$Feed = "$BaseUrl/api/feed"

# Prefer cookies file over live browser cookies.
$cookieFile = Join-Path $Root "temp\douyin_cookies.txt"
if ($env:DOUYIN_COOKIES_FROM_BROWSER -and (Test-Path $cookieFile)) {
    Remove-Item Env:DOUYIN_COOKIES_FROM_BROWSER -ErrorAction SilentlyContinue
}

function Test-UiUp {
    try {
        $resp = Invoke-WebRequest -Uri $Health -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -ne 200) { return $false }
        $body = $resp.Content | ConvertFrom-Json
        $features = @()
        if ($body.features) { $features = @($body.features) }
        if ($features -notcontains "channel_feed") { return $false }
        $feed = Invoke-WebRequest -Uri $Feed -UseBasicParsing -TimeoutSec 2
        if ($feed.StatusCode -ne 200) { return $false }
        $lib = Invoke-WebRequest -Uri $Library -UseBasicParsing -TimeoutSec 2
        return ($lib.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Stop-StaleUi {
    try {
        $conns = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
        foreach ($c in $conns) {
            Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    } catch { }
    Start-Sleep -Milliseconds 800
}

function Open-Ui {
    Start-Process $Url
}

# Recycle stale server (health OK but missing Phase 15 APIs).
try {
    $h = Invoke-WebRequest -Uri $Health -UseBasicParsing -TimeoutSec 2
    if ($h.StatusCode -eq 200) {
        $stale = $false
        try {
            $body = $h.Content | ConvertFrom-Json
            $features = @()
            if ($body.features) { $features = @($body.features) }
            if ($features -notcontains "channel_feed") { $stale = $true }
            Invoke-WebRequest -Uri $Feed -UseBasicParsing -TimeoutSec 2 | Out-Null
        } catch {
            $stale = $true
        }
        if ($stale) {
            Write-Host "VI Dub stale server (missing /api/feed) - restarting..."
            Stop-StaleUi
        }
    }
} catch { }

if (Test-UiUp) {
    Open-Ui
    exit 0
}

$pythonCmd = $null
foreach ($name in @("python", "py")) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) {
        $pythonCmd = $cmd
        break
    }
}
if (-not $pythonCmd) {
    Show-Error "Khong tim thay Python trong PATH.`nCai Python roi thu lai."
    exit 1
}

$logDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$outLog = Join-Path $logDir "webui_launch.out.log"
$errLog = Join-Path $logDir "webui_launch.err.log"

# Free log files if a previous process left them locked.
foreach ($f in @($outLog, $errLog)) {
    try {
        if (Test-Path $f) {
            Remove-Item -Force $f -ErrorAction Stop
        }
    } catch {
        $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
        if ($f -eq $outLog) {
            $outLog = Join-Path $logDir ("webui_launch.out." + $stamp + ".log")
        } else {
            $errLog = Join-Path $logDir ("webui_launch.err." + $stamp + ".log")
        }
    }
}

$argList = @("webui.py")
if ($pythonCmd.Name -eq "py.exe" -or $pythonCmd.Name -eq "py") {
    $argList = @("-3", "webui.py")
}

try {
    Start-Process -FilePath $pythonCmd.Source `
        -ArgumentList $argList `
        -WorkingDirectory $Root `
        -WindowStyle Minimized `
        -RedirectStandardOutput $outLog `
        -RedirectStandardError $errLog
} catch {
    Show-Error ("Khong start duoc webui:`n" + $_.Exception.Message)
    exit 1
}

$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    if (Test-UiUp) {
        $ok = $true
        break
    }
}

if ($ok) {
    Open-Ui
    exit 0
}

$tail = ""
if (Test-Path $errLog) {
    $tail = (Get-Content $errLog -Tail 20 -ErrorAction SilentlyContinue) -join "`n"
}
Show-Error ("UI chua san sang sau 30s.`nXem log:`n" + $errLog + "`n`n" + $tail)
exit 2
