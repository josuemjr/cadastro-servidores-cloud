Add-Type -AssemblyName System.Drawing
$paths = @(
  "$PSScriptRoot\..\app\static\icon.ico",
  "$PSScriptRoot\..\..\assets\app.ico"
)
foreach ($out in $paths) {
  $dir = Split-Path $out -Parent
  if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
  $bmp = New-Object System.Drawing.Bitmap 256,256
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $rect = New-Object System.Drawing.Rectangle 0,0,256,256
  $brush = New-Object System.Drawing.Drawing2D.LinearGradientBrush $rect, ([System.Drawing.Color]::FromArgb(255,0,120,212)), ([System.Drawing.Color]::FromArgb(255,0,69,120)), 45
  $g.FillRectangle($brush, 0, 0, 256, 256)
  $pen = New-Object System.Drawing.Pen ([System.Drawing.Color]::White), 8
  $g.DrawLine($pen, 40, 95, 216, 95)
  $g.FillPolygon([System.Drawing.Brushes]::White, @(
    [System.Drawing.Point]::new(50,95), [System.Drawing.Point]::new(206,95),
    [System.Drawing.Point]::new(226,135), [System.Drawing.Point]::new(30,135)
  ))
  $g.FillRectangle([System.Drawing.Brushes]::White, 118, 45, 20, 55)
  $g.FillEllipse([System.Drawing.Brushes]::Gold, 108, 28, 40, 40)
  $icon = [System.Drawing.Icon]::FromHandle($bmp.GetHicon())
  $fs = [System.IO.File]::Create($out)
  $icon.Save($fs)
  $fs.Close()
  $g.Dispose(); $bmp.Dispose(); $icon.Dispose()
  Write-Host "Created $out"
}
