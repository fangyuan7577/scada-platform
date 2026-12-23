@echo off
REM Run a command inside the project .venv: scripts\py -m pytest -q
setlocal
set "HERE=%~dp0.."
set "VENV=%HERE%\.venv\Scripts\python.exe"
if not exist "%VENV%" (
  echo [err] Project venv not found: %VENV%
  echo       Run scripts\setup.bat first.
  exit /b 1
)
pushd "%HERE%"
"%VENV%" %*
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
