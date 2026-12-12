#!/usr/bin/env python3
"""
紳士漫畫下載工具的本機網頁介面。

執行：
    python web_app.py --open

程式只會在本機 127.0.0.1 開啟伺服器，並嘗試用 Firefox 開啟網頁。
下載的圖片會放在本程式旁邊的 downloads 資料夾。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from wnacg_downloader import download_album


BASE_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = BASE_DIR / "downloads"
DEFAULT_PORT = 8765

HTML = r"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>紳士漫畫下載工具</title>
  <style>
    :root { color-scheme: dark; font-family: "Microsoft JhengHei", system-ui, sans-serif; }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; background: radial-gradient(circle at top, #3b1830, #130d18 58%); color: #fff7fb; }
    main { width: min(880px, calc(100% - 32px)); margin: 0 auto; padding: 56px 0; }
    .card { background: rgba(28, 18, 36, .92); border: 1px solid rgba(255,255,255,.14); border-radius: 24px; padding: 32px; box-shadow: 0 24px 70px rgba(0,0,0,.45); }
    h1 { margin: 0 0 10px; font-size: clamp(30px, 5vw, 46px); }
    .subtitle { color: #d9c7d6; line-height: 1.7; margin: 0 0 28px; }
    label { display: block; font-weight: 700; margin-bottom: 10px; }
    input[type="url"] { width: 100%; border: 1px solid #6d4b68; border-radius: 14px; background: #100a16; color: white; padding: 15px 16px; font-size: 16px; outline: none; }
    input[type="url"]:focus { border-color: #ff7ab8; box-shadow: 0 0 0 3px rgba(255,122,184,.2); }
    .options { display: flex; flex-wrap: wrap; gap: 18px; align-items: center; margin: 18px 0 24px; color: #eaddea; }
    .options label { display: inline-flex; gap: 8px; align-items: center; margin: 0; font-weight: 500; cursor: pointer; }
    button { border: 0; border-radius: 999px; padding: 13px 24px; font-size: 16px; font-weight: 800; cursor: pointer; background: linear-gradient(135deg, #ff5fa2, #a855f7); color: white; }
    button:disabled { opacity: .55; cursor: wait; }
    button.secondary { background: #34253f; border: 1px solid #6d4b68; }
    .actions { display: flex; flex-wrap: wrap; gap: 12px; }
    .status { margin-top: 26px; padding: 14px 16px; border-radius: 14px; background: #21162c; color: #f3d9ec; }
    pre { white-space: pre-wrap; word-break: break-word; min-height: 180px; max-height: 420px; overflow: auto; background: #0d0812; border: 1px solid #3c2946; border-radius: 16px; padding: 18px; line-height: 1.65; color: #e9dcf0; }
    .hint { color: #b9a5ba; font-size: 14px; line-height: 1.7; }
  </style>
</head>
<body>
  <main>
    <section class="card">
      <h1>紳士漫畫下載工具</h1>
      <p class="subtitle">貼上相簿網址，女王就會把圖片依序下載到這台電腦的 <strong>downloads</strong> 資料夾。</p>

      <label for="url">相簿網址</label>
      <input id="url" type="url" placeholder="https://www.wnacg.com/photos-index-aid-412819.html" autocomplete="off">

      <div class="options">
        <label><input id="zip" type="checkbox"> 下載後另外打包 ZIP</label>
      </div>

      <div class="actions">
        <button id="start">開始下載</button>
        <button id="openFolder" class="secondary" type="button">開啟 downloads 資料夾</button>
      </div>

      <div id="status" class="status">準備好了，請貼上相簿網址。</div>
      <pre id="log">尚未開始下載。</pre>
      <p class="hint">這個網頁只在本機執行；關閉啟動它的命令視窗後，網頁伺服器也會停止。</p>
    </section>
  </main>

  <script>
    const urlInput = document.querySelector('#url');
    const zipInput = document.querySelector('#zip');
    const startButton = document.querySelector('#start');
    const statusBox = document.querySelector('#status');
    const logBox = document.querySelector('#log');
    let polling = null;

    async function refreshStatus() {
      const response = await fetch('/api/status');
      const data = await response.json();
      statusBox.textContent = data.message;
      logBox.textContent = data.logs.length ? data.logs.join('\n') : '尚未開始下載。';
      logBox.scrollTop = logBox.scrollHeight;
      startButton.disabled = data.state === 'running';
      if (data.state !== 'running' && polling) {
        clearInterval(polling);
        polling = null;
      }
    }

    startButton.addEventListener('click', async () => {
      const url = urlInput.value.trim();
      if (!url) {
        statusBox.textContent = '請先貼上相簿網址。';
        urlInput.focus();
        return;
      }
      startButton.disabled = true;
      statusBox.textContent = '正在啟動下載……';
      const response = await fetch('/api/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url, zip: zipInput.checked })
      });
      const data = await response.json();
      statusBox.textContent = data.message;
      if (!response.ok) {
        startButton.disabled = false;
        return;
      }
      await refreshStatus();
      polling = setInterval(refreshStatus, 800);
    });

    document.querySelector('#openFolder').addEventListener('click', async () => {
      const response = await fetch('/api/open-folder', { method: 'POST' });
      const data = await response.json();
      statusBox.textContent = data.message;
    });

    urlInput.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') startButton.click();
    });

    refreshStatus();
  </script>
</body>
</html>
"""


class JobState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.state = "idle"
        self.message = "準備好了，請貼上相簿網址。"
        self.logs: list[str] = []
        self.result_folder = ""

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            return {
                "state": self.state,
                "message": self.message,
                "logs": list(self.logs),
                "result_folder": self.result_folder,
            }

    def start(self) -> bool:
        with self.lock:
            if self.state == "running":
                return False
            self.state = "running"
            self.message = "下載進行中，請稍候……"
            self.logs = []
            self.result_folder = ""
            return True

    def log(self, message: object = "") -> None:
        with self.lock:
            self.logs.append(str(message))

    def finish(self, folder: Path) -> None:
        with self.lock:
            self.state = "done"
            self.message = f"下載完成：{folder}"
            self.result_folder = str(folder)

    def fail(self, error: Exception) -> None:
        with self.lock:
            self.state = "error"
            self.message = f"下載失敗：{error}"
            self.logs.append(f"錯誤：{error}")


JOB = JobState()


def validate_album_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        raise ValueError("網址必須以 http:// 或 https:// 開頭。")
    if host != "wnacg.com" and not host.endswith(".wnacg.com"):
        raise ValueError("目前只接受 wnacg.com 的相簿網址。")
    return url.strip()


def run_download(url: str, make_zip: bool) -> None:
    try:
        folder = download_album(
            url=url,
            output_root=DOWNLOAD_DIR,
            workers=4,
            make_zip=make_zip,
            cookie="",
            delay=0.2,
            log=JOB.log,
        )
        JOB.finish(folder)
    except Exception as exc:
        JOB.fail(exc)


class Handler(BaseHTTPRequestHandler):
    server_version = "WnacgDownloader/1.0"

    def log_message(self, format: str, *args: object) -> None:
        # 避免命令視窗被每個網頁請求洗版。
        return

    def send_json(self, payload: dict[str, object], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/":
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/status":
            self.send_json(JOB.snapshot())
            return
        self.send_json({"message": "找不到這個頁面。"}, status=404)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/open-folder":
            DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
            try:
                if os.name == "nt":
                    os.startfile(DOWNLOAD_DIR)  # type: ignore[attr-defined]
                elif shutil.which("xdg-open"):
                    subprocess.Popen(["xdg-open", str(DOWNLOAD_DIR)])
                else:
                    raise OSError("這個系統不支援自動開啟資料夾。")
            except Exception as exc:
                self.send_json({"message": f"無法開啟資料夾：{exc}"}, status=500)
                return
            self.send_json({"message": f"已開啟資料夾：{DOWNLOAD_DIR}"})
            return

        if path != "/api/download":
            self.send_json({"message": "找不到這個操作。"}, status=404)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            url = validate_album_url(str(payload.get("url", "")))
            make_zip = bool(payload.get("zip", False))
        except Exception as exc:
            self.send_json({"message": str(exc)}, status=400)
            return

        if not JOB.start():
            self.send_json({"message": "已經有下載工作正在進行，請等它完成。"}, status=409)
            return

        thread = threading.Thread(target=run_download, args=(url, make_zip), daemon=True)
        thread.start()
        self.send_json({"message": "下載已開始。"})


def open_in_firefox(url: str) -> None:
    candidates = [
        shutil.which("firefox"),
        r"C:\Program Files\Mozilla Firefox\firefox.exe",
        r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            subprocess.Popen([candidate, url])
            return
    # 找不到 Firefox 時，改用系統預設瀏覽器，避免啟動失敗。
    webbrowser.open(url)


def main() -> int:
    parser = argparse.ArgumentParser(description="啟動紳士漫畫下載工具網頁介面")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="本機連接埠")
    parser.add_argument("--open", action="store_true", help="啟動後用 Firefox 開啟網頁")
    args = parser.parse_args()

    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"紳士漫畫下載工具已啟動：{url}")
    print("關閉這個視窗或按 Ctrl+C 可停止伺服器。")
    if args.open:
        threading.Timer(0.6, open_in_firefox, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器已停止。")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
