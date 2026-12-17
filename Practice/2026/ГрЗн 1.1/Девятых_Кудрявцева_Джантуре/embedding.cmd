@echo off
rem Embedding stage: train TransE and ComplEx, run clustering, classification, link prediction.
rem   embedding.cmd            - train and evaluate (results in output\embedding)
rem   embedding.cmd --load     - reuse the saved model, no training
rem   embedding.cmd --villain Char_Dabi
cd /d "%~dp0"
if not exist .venv (
    py -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -c "import pykeen" 2>nul || (
    .venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu || exit /b 1
    .venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
)
set PYTHONIOENCODING=utf-8
.venv\Scripts\python.exe -m embedding %*
