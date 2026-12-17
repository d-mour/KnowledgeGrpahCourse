@echo off
rem Collect data from the wiki. Arguments are passed through, e.g. run.cmd --limit 10
cd /d "%~dp0"
if not exist .venv (
    py -m venv .venv || exit /b 1
    .venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
)
set PYTHONIOENCODING=utf-8
.venv\Scripts\python.exe -m scraper %*
