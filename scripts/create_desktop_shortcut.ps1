$ErrorActionPreference = "Stop"

$projectDir = "C:\Users\malit\.gemini\antigravity\scratch\malitur-tur-analizi"
$launcher   = Join-Path $projectDir "launch_app.pyw"
$iconPath   = Join-Path $projectDir "www\assets\malitur_bus_logo_v2.ico"
$pythonw    = "C:\Users\malit\AppData\Local\Programs\Python\Python312\pythonw.exe"

if (-not (Test-Path $pythonw)) {
    $pyCmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($pyCmd) { $pythonw = $pyCmd.Source } else { $pythonw = (Get-Command python.exe).Source }
}

$desktopCandidates = @(
    [Environment]::GetFolderPath("Desktop"),
    "C:\Users\malit\OneDrive\Masaüstü"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique

$wsh = New-Object -ComObject WScript.Shell
foreach ($desk in $desktopCandidates) {
    $shortcutPath = Join-Path $desk "Malitur Tur Analizi.lnk"
    if (Test-Path $shortcutPath) {
        Remove-Item -Path $shortcutPath -Force
    }
    $shortcut = $wsh.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = "`"$launcher`""
    $shortcut.WorkingDirectory = $projectDir
    $shortcut.IconLocation = "$iconPath,0"
    $shortcut.Description = "Malitur Tur Analizi - Rakip Fiyat ve Program Karsilastirma"
    $shortcut.Save()
    Write-Output "SHORTCUT_UPDATED: $shortcutPath -> $iconPath"
}

# Refresh Windows Shell icon cache immediately
$sig = '[DllImport("shell32.dll")] public static extern void SHChangeNotify(int wEventId, int uFlags, IntPtr dwItem1, IntPtr dwItem2);'
$shell = Add-Type -MemberDefinition $sig -Name "ShellNotifyTurAnalizV3" -Namespace "Win32" -PassThru
$shell::SHChangeNotify(0x08000000, 0x0000, [IntPtr]::Zero, [IntPtr]::Zero)

if (Test-Path "$env:SystemRoot\System32\ie4uinit.exe") {
    Start-Process "$env:SystemRoot\System32\ie4uinit.exe" -ArgumentList "-show" -WindowStyle Hidden -ErrorAction SilentlyContinue
}
