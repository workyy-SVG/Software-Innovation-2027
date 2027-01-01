@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist "..\.venv\Scripts\python.exe" for %%I in ("..\.venv\Scripts") do set "PATH=%%~fI;%PATH%"
python server.py
if errorlevel 1 pause
