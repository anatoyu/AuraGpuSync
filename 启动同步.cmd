@echo off
cd /d "%~dp0"
where pythonw.exe >nul 2>nul
if errorlevel 1 (
  echo pythonw.exe not found in PATH. Install Python 3 and add it to PATH.
  pause
  exit /b 1
)
start "" pythonw.exe "%~dp0aura_gpu_sync.py"
