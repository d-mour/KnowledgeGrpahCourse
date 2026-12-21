@echo off
chcp 65001 >nul
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Сначала создайте окружение Python и установите requirements-console.txt. Инструкция: RDFLIB.md
    pause
    exit /b 1
)
echo Заполняю и проверяю RDF-граф.
".venv\Scripts\python.exe" -u console\build_graph.py
if errorlevel 1 (
    echo Не удалось собрать граф. Сообщение об ошибке приведено выше.
    pause
    exit /b 1
)
pause
