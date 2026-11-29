# Start the API (mock runs only) and the Vite dev server. Usage: scripts\dev.ps1 [-Db data\dev.db] [-Offline]
param([string]$Db = "data\dev.db", [switch]$Offline)
$root = Split-Path -Parent $PSScriptRoot
$env:SEXTANT_DB = $Db
if ($Offline) { $env:SEXTANT_OFFLINE = "1" }
Start-Process -NoNewWindow -FilePath "$root\.venv\Scripts\python.exe" -ArgumentList "-m", "uvicorn", "api.main:app", "--port", "8000" -WorkingDirectory $root
Set-Location "$root\web"
npm run dev
