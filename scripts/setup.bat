@echo off
REM Create project-local .venv and install dependencies (no global pollution).
setlocal
set "HERE=%~dp0.."
pushd "%HERE%"
REM Check Python major.minor >= 3.12 (locked numpy/scipy/scikit-learn require >=3.12)
python -c "import sys; sys.exit(0 if sys.version_info[:2]>=(3,12) else 1)" 2>nul
if errorlevel 1 (
  echo [error] Python 3.12+ required. Current python is too old or missing.
  popd
  exit /b 1
)
echo [1/3] Creating .venv ...
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto :err
)
echo [2/3] Installing dependencies ...
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :err
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :err
echo [3/3] Generating synthetic data ...
".venv\Scripts\python.exe" -m src.synth_data || goto :err
echo.
echo Done. Start dashboard:  scripts\run_app.bat
popd
exit /b 0
:err
echo [error] Install failed. Check network or Python version (need 3.12+).
popd
exit /b 1
