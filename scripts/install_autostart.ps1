$ErrorActionPreference = "Stop"

$projectDir = "C:\Users\malit\.gemini\antigravity\scratch\malitur-tur-analizi"
$serverPy   = Join-Path $projectDir "server.py"
$launcher   = Join-Path $projectDir "launch_app.pyw"
$iconPath   = Join-Path $projectDir "www\assets\malitur_bus_logo_v2.ico"
$pythonw    = "C:\Users\malit\AppData\Local\Programs\Python\Python312\pythonw.exe"
if (-not (Test-Path $pythonw)) {
    $pythonw = (Get-Command pythonw.exe -ErrorAction Stop).Source
}

$wsh = New-Object -ComObject WScript.Shell

# 1. Windows Startup shortcut -> keeps server running continuously in background on every boot
$startupDir = [Environment]::GetFolderPath("Startup")
if ($startupDir -and (Test-Path $startupDir)) {
    $bootLnk = Join-Path $startupDir "Malitur Tur Analizi Sunucu.lnk"
    $sc = $wsh.CreateShortcut($bootLnk)
    $sc.TargetPath = $pythonw
    $sc.Arguments = "`"$serverPy`" --host 0.0.0.0 --port 18843 --no-browser"
    $sc.WorkingDirectory = $projectDir
    $sc.IconLocation = "$iconPath,0"
    $sc.Description = "Malitur Tur Analizi Arka Plan Sunucusu (Masaustu + Mobil)"
    $sc.Save()
    Write-Output "AUTOSTART_INSTALLED: $bootLnk"
}

# 2. Desktop Mobile-View Shortcut alongside main Desktop shortcut
$desktopCandidates = @(
    [Environment]::GetFolderPath("Desktop"),
    "C:\Users\malit\OneDrive\Masaüstü"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique

foreach ($desk in $desktopCandidates) {
    $mobLnk = Join-Path $desk "Malitur Tur Analizi (Mobil).lnk"
    if (Test-Path $mobLnk) { Remove-Item -Path $mobLnk -Force }
    $m = $wsh.CreateShortcut($mobLnk)
    $m.TargetPath = $pythonw
    $m.Arguments = "`"$launcher`" --mobile"
    $m.WorkingDirectory = $projectDir
    $m.IconLocation = "$iconPath,0"
    $m.Description = "Malitur Tur Analizi - Mobil Gorunum"
    $m.Save()
    Write-Output "MOBILE_SHORTCUT_CREATED: $mobLnk"
}
