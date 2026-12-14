param([int]$Port = 8765)
$webDir = Join-Path $PSScriptRoot "web"
$env:PYTHONHOME = "C:\Program Files\QGIS 3.44.13\apps\Python312"
Write-Host "Menjalankan CASNMap Kemenkes di http://localhost:$Port (Ctrl+C untuk berhenti)..."
& "C:\Program Files\QGIS 3.44.13\bin\python.exe" -m http.server $Port --directory $webDir
