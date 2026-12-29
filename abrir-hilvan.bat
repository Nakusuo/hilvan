@echo off
rem Abre Hilvan con su propio Python
cd /d "%~dp0"
set PY=%LOCALAPPDATA%\hilvan-venv\Scripts\python.exe
if not exist "%PY%" (
  echo No encuentro %PY%
  pause
  exit /b 1
)
"%PY%" -m hilvan %*
if errorlevel 1 pause
