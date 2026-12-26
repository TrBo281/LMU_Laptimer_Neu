@echo off
title LMU Laptimer Bridge (Demo)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Die virtuelle Umgebung fehlt. Bitte zuerst einrichten:
  echo   python -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)
start "" /b cmd /c "ping -n 5 127.0.0.1 >nul & start http://127.0.0.1:8756/dashboard"
.venv\Scripts\python.exe run.py --demo %*
echo.
echo Die Demo-Bridge wurde beendet.
pause
