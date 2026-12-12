@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 wnacg_downloader.py %*
if errorlevel 1 (
  echo.
  echo Python 啟動失敗，改用 python 指令再試一次...
  python wnacg_downloader.py %*
)
echo.
pause
