@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
echo [run.py] ProactorEventLoop mode — Playwright works, no hot reload.
echo Use run_dev.bat for hot reload (Playwright disabled on Windows).
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8000"
python run.py
