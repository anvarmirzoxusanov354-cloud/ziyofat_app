@echo off
cd /d "%~dp0"
if not exist venv (
    echo Virtual muhit yaratilmoqda...
    python -m venv venv
    .\venv\Scripts\python.exe -m pip install -r requirements.txt
)
start "" http://127.0.0.1:8000
echo Server ishga tushmoqda... (To'xtatish uchun Ctrl+C bosing)
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
pause
