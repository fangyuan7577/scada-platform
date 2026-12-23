@echo off
REM 使用项目内 .venv 启动 Streamlit 看板
setlocal
set "HERE=%~dp0.."
set "VENV=%HERE%\.venv\Scripts\python.exe"
if not exist "%VENV%" (
  echo [err] 未找到 .venv，请先运行 scripts\setup.bat
  exit /b 1
)
pushd "%HERE%"
"%VENV%" -m streamlit run app.py
popd
