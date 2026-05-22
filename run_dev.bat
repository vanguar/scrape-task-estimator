@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
echo [run_dev.py] Hot reload mode — browser/Playwright runtime DISABLED on Windows (SelectorEventLoop).
echo Use run.bat for full Playwright support.
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8000"
python run_dev.py
