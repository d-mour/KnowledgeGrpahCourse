@echo off
setlocal DisableDelayedExpansion
if "%~2"=="" goto usage
set "EXPLORER_DIR=%~1"
set "SAVE_FILE=%~2"
set "OUTPUT_DIR=%~3"
if "%OUTPUT_DIR%"=="" set "OUTPUT_DIR=%~dp0..\..\output\%~nx2"
if not exist "%EXPLORER_DIR%\app\x2-data-lib-2.0.2.jar" (
  echo ERROR: Select the X2 Data Explorer 2.0.2 folder containing app and runtime.
  exit /b 2
)
if not exist "%SAVE_FILE%" (
  echo ERROR: Save file not found.
  exit /b 2
)
where python >nul 2>&1
if errorlevel 1 (
  echo ERROR: Install Python 3.10 or newer and add it to PATH.
  exit /b 2
)
set "JAVA_EXE=java"
if defined JAVA_HOME set "JAVA_EXE=%JAVA_HOME%\bin\java.exe"
if defined XCOM_JAVA_HOME set "JAVA_EXE=%XCOM_JAVA_HOME%\bin\java.exe"
python "%~dp0check_java.py"
if errorlevel 1 (
  echo Set XCOM_JAVA_HOME to a JDK 24 or newer and retry.
  exit /b 2
)
if not exist "%OUTPUT_DIR%\." mkdir "%OUTPUT_DIR%"
if not exist "%OUTPUT_DIR%\." (
  echo ERROR: Cannot create output folder "%OUTPUT_DIR%".
  exit /b 2
)
echo Exporting "%SAVE_FILE%" to "%OUTPUT_DIR%".
"%JAVA_EXE%" -Xmx3g --class-path "%EXPLORER_DIR%\app\*" "%~dp0ExportSnapshot.java" "%SAVE_FILE%" "%OUTPUT_DIR%\campaign_snapshot.json"
if errorlevel 1 exit /b 1
python "%~dp0build_project_export.py" "%OUTPUT_DIR%\campaign_snapshot.json" --output "%OUTPUT_DIR%\campaign_project.json"
if errorlevel 1 exit /b 1
echo Done. JSON files are in "%OUTPUT_DIR%".
exit /b 0
:usage
echo Usage: export.cmd "X2 Data Explorer folder" "save file" ["output folder"]
echo Requires JDK 24+ and Python. Default: output\SAVE_FILENAME in the project root.
echo Re-exporting the same save name replaces its JSON files.
exit /b 2
