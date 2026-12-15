@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在啟動紳士漫畫下載工具網頁...
echo 瀏覽器開啟後，請貼上相簿網址並按下「開始下載」。
echo 關閉這個視窗即可停止網頁伺服器。
echo.
set "PYCMD="
py -3 --version >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3"
if not defined PYCMD (
  python --version >nul 2>&1
  if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD (
  for %%P in ("%LocalAppData%\Programs\Python\Python314\python.exe" "%LocalAppData%\Programs\Python\Python313\python.exe" "%LocalAppData%\Programs\Python\Python312\python.exe" "%LocalAppData%\Programs\Python\Python311\python.exe" "C:\Python314\python.exe" "C:\Python313\python.exe" "C:\Python312\python.exe") do (
    if exist %%P set "PYCMD=%%~P"
  )
)
if not defined PYCMD (
  echo.
  echo 找不到 Python。請先安裝 Python 3.12 或更新版本。
  echo 安裝時請勾選「Add Python to PATH」，裝好後重新執行這個檔案。
  echo 正在開啟 Python 下載頁...
  start "" "https://www.python.org/downloads/"
  echo.
  pause
  exit /b 1
)
echo 使用 %PYCMD% 啟動...
%PYCMD% web_app.py --open
echo.
pause
