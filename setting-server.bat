@echo off
rem Double-click on the server device: opens the server settings page in the browser.
setlocal
cd /d "%~dp0"
title SKT PRIMA - Server settings

rem Use the project's virtual environment if there is one, otherwise Python on PATH.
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

echo Opening the server settings. Keep this window open while you edit; Ctrl+C closes it.
echo.
%PYTHON% skt-prima-automate-reporting-server\src\skt-prima-automate-reporting-server settings

echo.
if errorlevel 1 (echo It stopped with an error. Read the message above.) else (echo Done.)
echo.
pause
endlocal
