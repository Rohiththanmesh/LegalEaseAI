# Start LegalEaseAI locally without Docker (two windows)
# Usage: .\scripts\run_local.ps1
$root = Split-Path -Parent $PSScriptRoot
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"
Write-Host "Started LegalEaseAI backend (http://localhost:8000) and frontend (http://localhost:3000)."
