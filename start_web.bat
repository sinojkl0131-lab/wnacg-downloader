@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在啟動紳士漫畫下載工具網頁...
echo 瀏覽器開啟後，請貼上相簿網址並按下「開始下載」。
echo 關閉這個視窗即可停止網頁伺服器。
echo.
py -3 web_app.py --open
if errorlevel 1 (
  echo.
  echo Python 啟動失敗，改用 python 指令再試一次...
  python web_app.py --open
)
echo.
pause
