@echo off
REM 在项目目录内创建 .venv 并安装依赖（依赖装在项目附近，不污染全局环境）
setlocal
set "HERE=%~dp0.."
pushd "%HERE%"
echo [1/3] 创建 .venv ...
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto :err
)
echo [2/3] 安装依赖 ...
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :err
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :err
echo [3/3] 生成合成数据 ...
".venv\Scripts\python.exe" -m src.synth_data || goto :err
echo.
echo 完成。启动看板:  scripts\run_app.bat
popd
exit /b 0
:err
echo [error] 安装失败，请检查网络或 Python 版本（需 3.11+）。
popd
exit /b 1
