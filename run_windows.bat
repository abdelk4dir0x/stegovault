@echo off
setlocal
title StegoVault — Starting...
cd /d "%~dp0"

rem Prefer the Windows Python launcher, then fall back to python on PATH.
set "PY=py -3"
%PY% --version >nul 2>&1
if errorlevel 1 (
    set "PY=python"
    python --version >nul 2>&1
    if errorlevel 1 (
        echo Python 3.9+ was not found.
        echo Install it from https://python.org and enable "Add Python to PATH".
        pause
        exit /b 1
    )
)

echo Checking dependencies...
%PY% -m pip install -r requirements.txt -q

echo Launching StegoVault...
%PY% main.py
if errorlevel 1 pause
endlocal
