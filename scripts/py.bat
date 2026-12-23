@echo off
REM 在项目内 .venv 中运行命令：scripts\py run -m pytest -q
REM 或直接：scripts\py app
setlocal
set "HERE=%~dp0.."
set "VENV=%HERE%\.venv\Scripts\python.exe"
if not exist "%VENV%" (
  echo [err] 未找到项目虚拟环境 %VENV%
  echo       请先执行: scripts\setup.bat
  exit /b 1
)
pushd "%HERE%"
"%VENV%" %*
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
