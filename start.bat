@echo off
title iSpy
cd /d "%~dp0"

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python is not installed or not on PATH.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)

%PY% -c "import streamlit, reportlab, docx, requests, PIL" >nul 2>nul
if errorlevel 1 (
  echo Installing what iSpy needs - this happens once and takes a minute...
  %PY% -m pip install -r requirements.txt
)

%PY% launch.py
echo.
echo iSpy has stopped.
pause
