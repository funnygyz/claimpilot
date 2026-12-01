# 启动三个开发服务（各开一个窗口）
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent

Start-Process powershell -ArgumentList @(
    '-NoExit', '-Command',
    "Set-Location '$root\backend'; .\.venv\Scripts\Activate.ps1; python manage.py runserver 8000"
)

Start-Process powershell -ArgumentList @(
    '-NoExit', '-Command',
    "Set-Location '$root\ai-service'; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --reload --port 8001"
)

Start-Process powershell -ArgumentList @(
    '-NoExit', '-Command',
    "Set-Location '$root\web'; npm run dev"
)

'已启动：Django :8000 / FastAPI :8001 / Vue :5173'
