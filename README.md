# 紳士漫畫下載工具

這是一個在 Windows 本機執行的 Python 程式，支援紳士漫畫（wnacg）與 nhentai 相簿。把整個資料夾放進 `C:\6-Firefox` 後，就能用相簿網址下載圖片。

## 使用前準備

1. 安裝 Python 3，並在安裝畫面勾選 **Add python.exe to PATH**。
2. 本程式只使用 Python 標準函式庫，不需要另外安裝套件。

## 網頁介面（推薦）

1. 雙擊 `start_web.bat`。
2. 程式會在本機啟動網頁伺服器，並嘗試用 Firefox 開啟 `http://127.0.0.1:8766/`（若被佔用會自動往後找空的連接埠）。
3. 貼上相簿網址；需要一次下載多本時，按「＋ 新增連結欄位」增加欄位。
4. 按「選擇資料夾」挑選下載位置，或直接貼上完整路徑。
5. 按「開始下載」。按鈕文字、百分比與進度條會即時更新。
6. 完成後可按「開啟下載位置」查看圖片。
7. 關閉啟動程式的命令視窗，就會停止本機網頁伺服器。

## 瀏覽時收集連結（推薦）

不用一邊瀏覽一邊開下載器貼連結。安裝收集器後，看到喜歡的相簿就先加入清單，收集夠了再一次送進下載器。

1. 在 Firefox 安裝 Tampermonkey 附加元件。
2. 把本資料夾的 `link-collector.user.js` 拖進 Firefox，或在 Tampermonkey 管理面板新增腳本並貼上檔案內容，確認安裝。
3. 之後開啟 wnacg 或 nhentai 時，右下角會出現「👑 收集清單」按鈕。
4. 在相簿頁按「＋ 加入目前相簿」；在列表頁可按住 `Alt` 點相簿連結，直接加入清單（不會跳頁）。
5. 收集夠了，先執行 `start_web.bat` 啟動下載器，再按收集器的「送到下載器」。下載器網頁會自動把清單匯入欄位，確認下載位置後按「開始下載」。
6. 如果下載器還沒啟動，清單會保留在瀏覽器裡，不會消失；也可以按「複製全部」，再貼到下載器欄位（一次貼多行會自動拆成多個欄位）。

收集清單會保存在本機：瀏覽器端由 Tampermonkey 保存，送到下載器後保存在 `queue.json`，重開下載器仍看得到；下載完可按「清空收集清單」。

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

## 漫畫標記器（獨立腳本，與下載器無關）

`manga-marker.user.js` 是獨立的 Tampermonkey 腳本，不連下載器，只做標記：

1. 在 Tampermonkey 管理面板新增腳本，貼上 `manga-marker.user.js` 內容並儲存（和收集器同樣裝法，兩個腳本可以同時存在）。
2. 瀏覽 wnacg 或 nhentai 列表時，滑鼠移到封面上會出現「＋ 標記」。
3. 點標籤切換狀態：`＋ 標記` → `✓ 射了`（綠色）→ `✕ 不想看`（灰色，封面變暗）→ 取消。
4. 左下角面板可批次處理本頁全部漫畫（全部射了／全部不想看／清除本頁標記），也可看統計、匯入舊紀錄（貼上網址清單會標記為「射了」，貼上備份 JSON 會完整還原）、複製備份、清空。

紀錄只存在 Tampermonkey 裡，用「網站:相簿ID」辨認同一本漫畫。

## X 圖片影片下載按鈕（獨立腳本）

`x-media-downloader.user.js` 是獨立的 Tampermonkey 腳本，在 X（Twitter）貼文的圖片和影片右上角加「⬇」下載按鈕：

1. 在 Tampermonkey 管理面板新增腳本，貼上 `x-media-downloader.user.js` 內容並儲存。
2. 圖片按鈕會抓原圖（`name=orig`），檔名是 `推文ID_第幾張.副檔名`。
3. 影片按鈕會抓 X 回傳資料裡最高畫質的 MP4；剛滑到、還沒抓到連結時，先讓影片播幾秒再按一次。
