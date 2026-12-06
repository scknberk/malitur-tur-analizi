#!/usr/bin/env python3
"""
Converts the uploaded bus+analytics logo PNG into a 100% native Windows HD ICO:
  - 256px PNG frame + 128, 64, 48, 40, 32, 24px 32-bit ARGB BMP DIB frames
  - Versioned filename (malitur_bus_logo_v2.ico) to bust Windows Explorer icon cache immediately
  - Crisp transparent-corner PNGs for web/PWA/Edge taskbar
"""

import shutil
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "www" / "assets"
SOURCE_PNG = ASSETS / "logo-source.png"
OUT_ICO = ASSETS / "malitur_bus_logo_v2.ico"
OUT_FAVICON = ROOT / "www" / "favicon.ico"

PS_SCRIPT = r"""
param([string]$InputPath, [string]$OutDir)
Add-Type -AssemblyName System.Drawing

$src = [System.Drawing.Bitmap]::new($InputPath)
$w = $src.Width
$h = $src.Height
$work = [System.Drawing.Bitmap]::new($w, $h, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
$g0 = [System.Drawing.Graphics]::FromImage($work)
$g0.DrawImage($src, 0, 0, $w, $h)
$g0.Dispose()
$src.Dispose()

$rect = [System.Drawing.Rectangle]::new(0, 0, $w, $h)
$bmpData = $work.LockBits($rect, [System.Drawing.Imaging.ImageLockMode]::ReadWrite, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
$stride = $bmpData.Stride
$bytes = New-Object byte[] ($stride * $h)
[System.Runtime.InteropServices.Marshal]::Copy($bmpData.Scan0, $bytes, 0, $bytes.Length)

$visited = New-Object bool[] ($w * $h)
$q = New-Object System.Collections.Generic.Queue[int]

function EnqueueIfLight($x, $y) {
    $idx = $y * $w + $x
    if ($visited[$idx]) { return }
    $off = $y * $stride + $x * 4
    $b = $bytes[$off]; $g = $bytes[$off+1]; $r = $bytes[$off+2]
    if ($r -gt 215 -and $g -gt 215 -and $b -gt 215) {
        $visited[$idx] = $true
        $q.Enqueue($idx)
    }
}

for ($x = 0; $x -lt $w; $x++) { EnqueueIfLight $x 0; EnqueueIfLight $x ($h - 1) }
for ($y = 0; $y -lt $h; $y++) { EnqueueIfLight 0 $y; EnqueueIfLight ($w - 1) $y }

while ($q.Count -gt 0) {
    $idx = $q.Dequeue()
    $y = [int][Math]::Floor($idx / $w)
    $x = $idx - $y * $w
    $off = $y * $stride + $x * 4
    $bytes[$off+3] = 0
    if ($x -gt 0) { EnqueueIfLight ($x - 1) $y }
    if ($x -lt ($w - 1)) { EnqueueIfLight ($x + 1) $y }
    if ($y -gt 0) { EnqueueIfLight $x ($y - 1) }
    if ($y -lt ($h - 1)) { EnqueueIfLight $x ($y + 1) }
}

$minX = $w; $minY = $h; $maxX = 0; $maxY = 0
for ($y = 0; $y -lt $h; $y++) {
    for ($x = 0; $x -lt $w; $x++) {
        $off = $y * $stride + $x * 4
        if ($bytes[$off+3] -gt 0) {
            $b = $bytes[$off]; $g = $bytes[$off+1]
            $nearTrans = $false
            if ($x -gt 0 -and $bytes[$off-1] -eq 0) { $nearTrans = $true }
            elseif ($x -lt ($w - 1) -and $bytes[$off+7] -eq 0) { $nearTrans = $true }
            elseif ($y -gt 0 -and $bytes[$off - $stride + 3] -eq 0) { $nearTrans = $true }
            elseif ($y -lt ($h - 1) -and $bytes[$off + $stride + 3] -eq 0) { $nearTrans = $true }
            if ($nearTrans -and $g -gt 140 -and $b -gt 140) {
                $alpha = [int][Math]::Max(0, [Math]::Min(255, (255 - (($g + $b) / 2)) * 2.2))
                $bytes[$off+3] = [byte]$alpha
            }
            if ($bytes[$off+3] -gt 20) {
                if ($x -lt $minX) { $minX = $x }
                if ($x -gt $maxX) { $maxX = $x }
                if ($y -lt $minY) { $minY = $y }
                if ($y -gt $maxY) { $maxY = $y }
            }
        }
    }
}

[System.Runtime.InteropServices.Marshal]::Copy($bytes, 0, $bmpData.Scan0, $bytes.Length)
$work.UnlockBits($bmpData)

$bw = $maxX - $minX + 1
$bh = $maxY - $minY + 1
$side = [Math]::Max($bw, $bh)
$pad = [int][Math]::Round($side * 0.03)
$canvasSide = $side + $pad * 2

$cropped = [System.Drawing.Bitmap]::new($canvasSide, $canvasSide, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
$gc = [System.Drawing.Graphics]::FromImage($cropped)
$gc.Clear([System.Drawing.Color]::Transparent)
$gc.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$gc.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
$dx = [int](($canvasSide - $bw) / 2)
$dy = [int](($canvasSide - $bh) / 2)
$gc.DrawImage($work, [System.Drawing.Rectangle]::new($dx, $dy, $bw, $bh), [System.Drawing.Rectangle]::new($minX, $minY, $bw, $bh), [System.Drawing.GraphicsUnit]::Pixel)
$gc.Dispose()
$work.Dispose()

$sizes = @(256, 192, 128, 64, 48, 40, 32, 24)
foreach ($s in $sizes) {
    $out = [System.Drawing.Bitmap]::new($s, $s, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $gr = [System.Drawing.Graphics]::FromImage($out)
    $gr.Clear([System.Drawing.Color]::Transparent)
    $gr.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $gr.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
    $gr.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $gr.DrawImage($cropped, 0, 0, $s, $s)
    $gr.Dispose()

    $out.Save((Join-Path $OutDir ("icon-" + $s + ".png")), [System.Drawing.Imaging.ImageFormat]::Png)

    # Also dump raw BGRA bytes for native 32-bit BMP DIB ICO frames (sizes < 256)
    if ($s -lt 256) {
        $r2 = [System.Drawing.Rectangle]::new(0, 0, $s, $s)
        $bd = $out.LockBits($r2, [System.Drawing.Imaging.ImageLockMode]::ReadOnly, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $raw = New-Object byte[] ($s * $s * 4)
        [System.Runtime.InteropServices.Marshal]::Copy($bd.Scan0, $raw, 0, $raw.Length)
        $out.UnlockBits($bd)
        [System.IO.File]::WriteAllBytes((Join-Path $OutDir ("icon-" + $s + ".bgra")), $raw)
    }
    $out.Dispose()
}
$cropped.Dispose()
Write-Output "BMP_PNG_READY"
"""


def encode_bmp_dib_from_bgra(size: int, bgra: bytes) -> bytes:
    xor_data = bytearray()
    and_row_stride = ((size + 31) // 32) * 4
    and_data = bytearray()
    row_bytes = size * 4

    # BMP DIB is bottom-up
    for y in range(size - 1, -1, -1):
        start = y * row_bytes
        row = bgra[start : start + row_bytes]
        xor_data.extend(row)
        mask_row = bytearray(and_row_stride)
        for x in range(size):
            if row[x * 4 + 3] < 128:
                mask_row[x // 8] |= 1 << (7 - (x % 8))
        and_data.extend(mask_row)

    bmi = struct.pack(
        "<IIIHHIIIIII",
        40, size, size * 2, 1, 32, 0,
        len(xor_data) + len(and_data),
        0, 0, 0, 0,
    )
    return bmi + bytes(xor_data) + bytes(and_data)


def pack_ico(frames):
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries, blobs = [], []
    for s, blob in frames:
        dim = 0 if s >= 256 else s
        entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset))
        blobs.append(blob)
        offset += len(blob)
    return header + b"".join(entries) + b"".join(blobs)


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    uploaded = Path(r"C:\Users\malit\.gemini\antigravity\brain\cf8995cf-ec36-486a-9b0a-5d2bca1e59f0\.user_uploaded\media_1796552293643_9348a7da.png")
    if uploaded.exists():
        shutil.copy2(uploaded, SOURCE_PNG)

    ps_file = ROOT / "scripts" / "_render_logo.ps1"
    ps_file.write_text(PS_SCRIPT, encoding="utf-8")
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_file), "-InputPath", str(SOURCE_PNG), "-OutDir", str(ASSETS)],
            capture_output=True,
            text=True,
            check=True,
        )
        print(res.stdout.strip())
    finally:
        ps_file.unlink(missing_ok=True)

    frames = [(256, (ASSETS / "icon-256.png").read_bytes())]
    for s in (128, 64, 48, 40, 32, 24):
        bgra_path = ASSETS / f"icon-{s}.bgra"
        frames.append((s, encode_bmp_dib_from_bgra(s, bgra_path.read_bytes())))
        bgra_path.unlink(missing_ok=True)

    ico_bytes = pack_ico(frames)
    OUT_ICO.write_bytes(ico_bytes)
    OUT_FAVICON.write_bytes(ico_bytes)
    print(f"NATIVE_ICO_READY: {OUT_ICO} ({len(ico_bytes)} bytes)")


if __name__ == "__main__":
    main()
