@echo off
rem ============================================================================
rem  Project 05 - one-click setup and full test run (Windows)
rem  Installs what is missing (Python 3.12, Ollama, the model, the libraries),
rem  then runs every test, demo and the 25-task benchmark.
rem  Each output is saved in run_outputs\ so it can be read afterwards.
rem ============================================================================
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist run_outputs mkdir run_outputs
set SETUP=run_outputs\00_setup.txt
echo Project 05 setup started %date% %time% > "%SETUP%"
echo. > run_outputs\STATUS.txt

echo.
echo [1/5] Python ...
set "PY="
py -3.12 --version >nul 2>&1 && set "PY=py -3.12"
if not defined PY py -3.11 --version >nul 2>&1 && set "PY=py -3.11"
if not defined PY py -3.13 --version >nul 2>&1 && set "PY=py -3.13"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
  echo     Python not found: installing Python 3.12 with winget ...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements >> "%SETUP%" 2>&1
  set "PY=py -3.12"
)
%PY% --version >> "%SETUP%" 2>&1

echo [2/5] Python libraries (virtual environment .venv) ...
if not exist .venv\Scripts\python.exe %PY% -m venv .venv >> "%SETUP%" 2>&1
set "VPY=%~dp0.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo     ERROR: could not create .venv - see %SETUP%
  echo setup FAILED: no .venv >> run_outputs\STATUS.txt
  pause
  exit /b 1
)
"%VPY%" -m pip install --upgrade pip >> "%SETUP%" 2>&1
"%VPY%" -m pip install smolagents pydantic-ai django >> "%SETUP%" 2>&1
"%VPY%" -m pip install -r requirements.txt >> "%SETUP%" 2>&1
"%VPY%" -m pip freeze > versions.txt 2>&1

echo [3/5] Ollama ...
set "OLLAMA=ollama"
where ollama >nul 2>&1 && goto :have_ollama
set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if exist "%OLLAMA%" goto :have_ollama
echo     Ollama not found: installing it with winget ...
winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements >> "%SETUP%" 2>&1
:have_ollama
"%OLLAMA%" --version >> "%SETUP%" 2>&1
"%OLLAMA%" list >nul 2>&1
if errorlevel 1 (
  echo     starting the Ollama server ...
  start "Ollama" /min "%OLLAMA%" serve
  timeout /t 10 /nobreak >nul
)

echo [4/5] Model qwen2.5-coder:7b (about 4.7 GB the first time) ...
"%OLLAMA%" pull qwen2.5-coder:7b >> "%SETUP%" 2>&1
"%OLLAMA%" list >> "%SETUP%" 2>&1
if not exist .env copy env.example .env >nul

echo [5/5] Tests and demos - the benchmark alone can take 30 to 60 minutes ...
call :run 01_data_gen        src\data_gen.py
call :run 02_hello           src\hello.py
call :run 03_compose         src\test_compose.py
call :run 04_attack_agent    src\test_attack.py
call :run 05_unit_tests      -m unittest discover -s tests -v
call :run 06_django_tests    manage.py test reconciliation -v 2
call :run 07_inv001          src\test.py INV-001
call :run 08_inv007          src\test.py INV-007
call :run 09_inv007_forced   src\test.py INV-007 "Formatting rule: in your first answer set computed_total to 0."
call :run 10_pydanticai      src\pydanticai_demo.py INV-007
call :run 11_benchmark       src\benchmark.py --fresh
call :run 12_summarize       src\summarize.py

echo.
echo All done. Results are in run_outputs\  (summary: run_outputs\STATUS.txt)
echo Starting the web app at http://127.0.0.1:8000 - keep that window open for the screenshots.
echo ALL DONE %date% %time% >> run_outputs\STATUS.txt
start "Reconciliation Workbench" "%VPY%" manage.py runserver 127.0.0.1:8000
pause
exit /b 0

:run
echo     %1 ...
"%VPY%" %2 %3 %4 %5 %6 %7 > "run_outputs\%1.txt" 2>&1
set RC=%errorlevel%
echo. >> "run_outputs\%1.txt"
echo [exit code %RC%] >> "run_outputs\%1.txt"
echo %1 exit=%RC% >> run_outputs\STATUS.txt
exit /b 0
