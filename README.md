# 紳士漫畫下載工具

這是一個在 Windows 本機執行的 Python 程式，支援紳士漫畫（wnacg）與 nhentai 相簿。把整個資料夾放進 `C:\6-Firefox` 後，就能用相簿網址下載圖片。

## 使用前準備

1. 安裝 Python 3，並在安裝畫面勾選 **Add python.exe to PATH**。
2. 本程式只使用 Python 標準函式庫，不需要另外安裝套件。

## 網頁介面（推薦）

1. 雙擊 `start_web.bat`。
2. 程式會在本機啟動網頁伺服器，並嘗試用 Firefox 開啟 `http://127.0.0.1:8765/`。
3. 貼上相簿網址；需要一次下載多本時，按「＋ 新增連結欄位」增加欄位。
4. 按「選擇資料夾」挑選下載位置，或直接貼上完整路徑。
5. 按「開始下載」。按鈕文字、百分比與進度條會即時更新。
6. 完成後可按「開啟下載位置」查看圖片。
7. 關閉啟動程式的命令視窗，就會停止本機網頁伺服器。

## 命令列用法

1. 雙擊 `download.bat`。
2. 貼上相簿網址，例如：
   `https://www.wnacg.com/photos-index-aid-412819.html` 或 `https://nhentai.net/g/703510/`
3. 按 Enter，等待下載完成。
4. 圖片會放在程式旁邊的 `downloads\<漫畫標題>` 資料夾，依 `0001.jpg`、`0002.jpg`……排序。

如果把程式放在 `C:\6-Firefox`，下載位置就是：

```text
C:\6-Firefox\downloads\<漫畫標題>
```

## 指令用法

在資料夾開啟 PowerShell 或命令提示字元：

```powershell
py -3 wnacg_downloader.py "https://www.wnacg.com/photos-index-aid-412819.html"
```


指定下載位置：

```powershell
py -3 wnacg_downloader.py --out "C:\6-Firefox\downloads" "相簿網址"
```

批次下載：建立 `urls.txt`，每行放一個相簿網址，再執行：

```powershell
py -3 wnacg_downloader.py --list urls.txt
```

## 續傳

中途中斷或少數圖片失敗時，重新執行同一個指令即可。已經下載完成的圖片會自動跳過。

## 如果下載失敗

- 先確認相簿網址能在瀏覽器正常開啟。
- nhentai 會先顯示年齡驗證頁。請先在 Firefox 開啟 nhentai 相簿並完成驗證；程式會自動沿用 Firefox 已保存的 nhentai Cookie（只在本機讀取，不會顯示或上傳內容），再重新下載即可。
- 如果網站要求登入或驗證，請先在瀏覽器完成，再重新執行。
- 若仍然失敗，把 PowerShell 顯示的錯誤訊息，或瀏覽器另存的相簿頁面 HTML 傳給薇薇安，就能依實際版面修正解析規則。
