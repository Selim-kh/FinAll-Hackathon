# Raskl - one command to start (http://localhost:8000)
Set-Location $PSScriptRoot
if (-not (Test-Path .\raskl.db)) { .\.venv\Scripts\python.exe -m scripts.seed }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
