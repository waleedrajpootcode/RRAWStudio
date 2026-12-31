# Permanent backend launcher for RRAW Studio
# Run this in a separate terminal and KEEP IT OPEN while using the UI
$ROOT = "D:\RRAWStudio"
$SERVER = "$ROOT\apps\server"
$py = "$SERVER\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
Write-Host "Starting RRAW Studio backend on http://127.0.0.1:8001"
Write-Host "Press Ctrl+C to stop"
Set-Location $SERVER
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8001
