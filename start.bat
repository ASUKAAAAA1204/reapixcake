@echo off
setlocal
cd /d "%~dp0"

if not exist "app\backend\.venv\Scripts\python.exe" (
  echo [错误] 后端虚拟环境缺失：app\backend\.venv
  echo 请先执行：cd app\backend ^&^& uv sync
  pause
  exit /b 1
)

if not exist "app\frontend\dist\index.html" (
  echo [构建] 前端产物缺失，正在构建...
  pushd app\frontend
  call npm run build
  popd
)

if not exist "app\frontend\node_modules\electron\dist\electron.exe" (
  echo [安装] Electron 运行时缺失，正在安装...
  pushd app\frontend
  set ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/
  call npm install --no-audit --no-fund
  call node node_modules\electron\install.js
  popd
)

start "" "%~dp0app\frontend\node_modules\electron\dist\electron.exe" "%~dp0app\electron\main.js"
