@echo off
rem Starts the Django web app for manual testing (does not change any code).
cd /d "%~dp0"
set PYTHONUTF8=1
set "OLLAMA=ollama"
where ollama >nul 2>&1 || set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
"%OLLAMA%" list >nul 2>&1
if errorlevel 1 (
  echo Starting the Ollama server ...
  start "Ollama" /min "%OLLAMA%" serve
  timeout /t 8 /nobreak >nul
)
echo Opening http://127.0.0.1:8000 in your browser in a few seconds ...
start "" cmd /c "timeout /t 6 /nobreak >nul & start http://127.0.0.1:8000"
echo Keep this window open while you test. Close it (or press Ctrl+C) to stop the web app.
".venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000
pause
