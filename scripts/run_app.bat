@echo off
REM Start Streamlit dashboard using the project-local .venv
setlocal
set "HERE=%~dp0.."
set "VENV=%HERE%\.venv\Scripts\python.exe"
if not exist "%VENV%" (
  echo [err] .venv not found. Run scripts\setup.bat first.
  exit /b 1
)
pushd "%HERE%"
"%VENV%" -m streamlit run app.py
popd
