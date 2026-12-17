@echo off
rem Offline tests of the wiki parsing
cd /d "%~dp0"
if not exist .venv (
    py -m venv .venv || exit /b 1
    .venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
)
set PYTHONIOENCODING=utf-8
.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
