@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.ps1 from this folder first. See README.md for prerequisites.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m cutatlas serve --open %*
if errorlevel 1 (
  echo The server has stopped. Check the output above and README.md.
  pause
  exit /b 1
)
endlocal
