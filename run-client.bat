@echo off
setlocal
cd /d "%~dp0"
title SKT PRIMA - Client

set "PYTHON="
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
if not defined PYTHON where python >nul 2>nul && set "PYTHON=python"
if not defined PYTHON where py >nul 2>nul && set "PYTHON=py -3"
if not defined PYTHON (
    echo Python was not found. Install Python 3.10 or newer from https://www.python.org/
    echo and tick "Add python.exe to PATH" during the installation.
    echo.
    pause
    exit /b 1
)

rem Seconds the window stays open after every device was delivered.
set "CLOSE_AFTER_SECONDS=10"

echo Fetching the reports of every device.
echo.
%PYTHON% skt-prima-automate-reporting-client\src\skt-prima-automate-reporting-client run
set "RESULT=%errorlevel%"

echo.
if not "%RESULT%"=="0" (
    echo It stopped with an error. Read the message above.
    echo.
    pause
    endlocal & exit /b %RESULT%
)
echo Done. This window closes in %CLOSE_AFTER_SECONDS% seconds. Press any key to close it now.
timeout /t %CLOSE_AFTER_SECONDS% >nul 2>nul
endlocal & exit /b 0
