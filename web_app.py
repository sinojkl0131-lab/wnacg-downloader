#!/usr/bin/env python3
"""
紳士漫畫下載工具的本機網頁介面。

執行：
    python web_app.py --open

程式只會在本機 127.0.0.1 開啟伺服器，並嘗試用 Firefox 開啟網頁。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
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
    main { width: min(920px, calc(100% - 32px)); margin: 0 auto; padding: 48px 0; }
    .card { background: rgba(28, 18, 36, .94); border: 1px solid rgba(255,255,255,.14); border-radius: 24px; padding: 32px; box-shadow: 0 24px 70px rgba(0,0,0,.45); }
    h1 { margin: 0 0 10px; font-size: clamp(30px, 5vw, 46px); }
    .subtitle { color: #d9c7d6; line-height: 1.7; margin: 0 0 28px; }
    .field-label { display: block; font-weight: 800; margin: 24px 0 10px; }
    input[type="url"], input[type="text"] { width: 100%; border: 1px solid #6d4b68; border-radius: 14px; background: #100a16; color: white; padding: 14px 16px; font-size: 16px; outline: none; }
    input:focus { border-color: #ff7ab8; box-shadow: 0 0 0 3px rgba(255,122,184,.2); }
    .url-row { display: grid; grid-template-columns: 1fr auto; gap: 10px; margin-bottom: 10px; }
    .path-row { display: grid; grid-template-columns: 1fr auto; gap: 10px; }
    button { border: 0; border-radius: 999px; padding: 12px 22px; font-size: 16px; font-weight: 800; cursor: pointer; background: linear-gradient(135deg, #ff5fa2, #a855f7); color: white; transition: transform .15s ease, opacity .15s ease; }
    button:hover:not(:disabled) { transform: translateY(-1px); }
    button:disabled { opacity: .55; cursor: wait; }
    button.secondary { background: #34253f; border: 1px solid #6d4b68; }
    button.remove { width: 48px; padding: 0; background: #2a1b33; border: 1px solid #6d4b68; font-size: 22px; }
    .options { display: flex; flex-wrap: wrap; gap: 18px; align-items: center; margin: 18px 0 24px; color: #eaddea; }
    .options label { display: inline-flex; gap: 8px; align-items: center; cursor: pointer; }
    .actions { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
    #start { min-width: 190px; }
    .status { margin-top: 26px; padding: 14px 16px; border-radius: 14px; background: #21162c; color: #f3d9ec; line-height: 1.6; }
    .progress-wrap { margin-top: 18px; }
    .progress-head { display: flex; justify-content: space-between; gap: 16px; align-items: baseline; margin-bottom: 9px; }
    #percentText { font-size: 34px; font-weight: 900; letter-spacing: .02em; }
    #progressDetail { color: #d9c7d6; text-align: right; }
    .progress-track { height: 20px; overflow: hidden; border-radius: 999px; background: #160f20; border: 1px solid #4b3356; }
    #progressBar { width: 0%; height: 100%; border-radius: inherit; background: linear-gradient(90deg, #ff5fa2, #c084fc, #67e8f9); background-size: 200% 100%; transition: width .35s ease; }
    .progress-track.loading #progressBar { animation: shine 1.2s linear infinite; }
    @keyframes shine { from { background-position: 0% 0; } to { background-position: 200% 0; } }
    pre { white-space: pre-wrap; word-break: break-word; min-height: 170px; max-height: 400px; overflow: auto; background: #0d0812; border: 1px solid #3c2946; border-radius: 16px; padding: 18px; line-height: 1.65; color: #e9dcf0; }
    .hint { color: #b9a5ba; font-size: 14px; line-height: 1.7; }
    @media (max-width: 620px) {
      .card { padding: 22px; }
      .path-row { grid-template-columns: 1fr; }
      .progress-head { align-items: flex-start; flex-direction: column; gap: 2px; }
      #progressDetail { text-align: left; }
    }
  </style>
</head>
<body>
  <main>
    <section class="card">
      <h1>紳士漫畫下載工具</h1>
      <p class="subtitle">一次貼上多個相簿網址，選擇下載位置，女王會依序下載並即時顯示進度。</p>

      <span class="field-label">相簿網址</span>
      <div id="urlFields"></div>
      <button id="addUrl" class="secondary" type="button">＋ 新增連結欄位</button>

      <label class="field-label" for="outputDir">下載位置</label>
      <div class="path-row">
        <input id="outputDir" type="text" autocomplete="off" spellcheck="false">
        <button id="chooseFolder" class="secondary" type="button">選擇資料夾</button>
      </div>
      <p class="hint">可以按「選擇資料夾」開啟 Windows 選取視窗，也可以直接貼上完整路徑，例如 C:\6-Firefox\downloads。</p>

      <div class="options">
        <label><input id="zip" type="checkbox"> 每本下載後另外打包 ZIP</label>
      </div>

      <div class="actions">
        <button id="start" type="button">開始下載</button>
        <button id="openFolder" class="secondary" type="button">開啟下載位置</button>
      </div>

      <div id="status" class="status">準備好了，請貼上相簿網址。</div>

      <section class="progress-wrap" aria-label="下載進度">
        <div class="progress-head">
          <div id="percentText">0%</div>
          <div id="progressDetail">尚未開始</div>
        </div>
        <div id="progressTrack" class="progress-track">
          <div id="progressBar"></div>
        </div>
      </section>

      <pre id="log">尚未開始下載。</pre>
      <p class="hint">這個網頁只在本機執行；關閉啟動它的命令視窗後，網頁伺服器也會停止。</p>
    </section>
  </main>

  <script>
    const urlFields = document.querySelector('#urlFields');
    const outputDirInput = document.querySelector('#outputDir');
    const zipInput = document.querySelector('#zip');
    const startButton = document.querySelector('#start');
    const statusBox = document.querySelector('#status');
    const logBox = document.querySelector('#log');
    const percentText = document.querySelector('#percentText');
    const progressDetail = document.querySelector('#progressDetail');
    const progressTrack = document.querySelector('#progressTrack');
    const progressBar = document.querySelector('#progressBar');
    let polling = null;

    outputDirInput.value = localStorage.getItem('wnacg-output-dir') || '';

    function updateRemoveButtons() {
      const rows = [...urlFields.querySelectorAll('.url-row')];
      rows.forEach((row) => {
        row.querySelector('.remove').disabled = rows.length === 1;
      });
    }

    function addUrlField(value = '') {
      const row = document.createElement('div');
      row.className = 'url-row';
      row.innerHTML = `
        <input type="url" placeholder="https://www.wnacg.com/photos-index-aid-412819.html" autocomplete="off">
        <button class="remove" type="button" title="移除這個欄位" aria-label="移除這個欄位">×</button>
      `;
      const input = row.querySelector('input');
      input.value = value;
      input.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') startButton.click();
      });
      row.querySelector('.remove').addEventListener('click', () => {
        row.remove();
        updateRemoveButtons();
      });
      urlFields.appendChild(row);
      updateRemoveButtons();
      return input;
    }

    addUrlField();
    document.querySelector('#addUrl').addEventListener('click', () => addUrlField().focus());

    function renderProgress(data) {
      const percent = Math.max(0, Math.min(100, Number(data.percent || 0)));
      percentText.textContent = `${percent}%`;
      progressBar.style.width = `${percent}%`;
      progressTrack.classList.toggle('loading', data.state === 'running');

      if (data.state === 'running') {
        startButton.textContent = `下載中 ${percent}%`;
        if (data.phase === 'collecting') {
          progressDetail.textContent = `正在讀取第 ${data.album_current}/${data.album_total} 本相簿……`;
        } else if (data.image_total) {
          progressDetail.textContent = `第 ${data.album_current}/${data.album_total} 本・已完成 ${data.image_current}/${data.image_total} 張`;
        } else {
          progressDetail.textContent = `第 ${data.album_current}/${data.album_total} 本`;
        }
      } else if (data.state === 'done') {
        startButton.textContent = '下載完成 100%';
        progressDetail.textContent = `已完成 ${data.album_total} 本`;
      } else if (data.state === 'error') {
        startButton.textContent = '重新下載';
        progressDetail.textContent = '下載發生錯誤，請查看下方紀錄';
      } else {
        startButton.textContent = '開始下載';
        progressDetail.textContent = '尚未開始';
      }
    }

    async function refreshStatus() {
      const response = await fetch('/api/status');
      const data = await response.json();
      statusBox.textContent = data.message;
      logBox.textContent = data.logs.length ? data.logs.join('\n') : '尚未開始下載。';
      logBox.scrollTop = logBox.scrollHeight;
      if (data.output_dir && !outputDirInput.value) outputDirInput.value = data.output_dir;
      renderProgress(data);
      startButton.disabled = data.state === 'running';
      if (data.state !== 'running' && polling) {
        clearInterval(polling);
        polling = null;
      }
    }

    startButton.addEventListener('click', async () => {
      const urls = [...urlFields.querySelectorAll('input')]
        .map((input) => input.value.trim())
        .filter(Boolean);
      if (!urls.length) {
        statusBox.textContent = '請至少貼上一個相簿網址。';
        urlFields.querySelector('input').focus();
        return;
      }

      localStorage.setItem('wnacg-output-dir', outputDirInput.value.trim());
      startButton.disabled = true;
      startButton.textContent = '準備下載 0%';
      statusBox.textContent = '正在啟動下載……';

      const response = await fetch('/api/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          urls,
          output_dir: outputDirInput.value.trim(),
          zip: zipInput.checked
        })
      });
      const data = await response.json();
      statusBox.textContent = data.message;
      if (!response.ok) {
        startButton.disabled = false;
        startButton.textContent = '開始下載';
        return;
      }
      await refreshStatus();
      polling = setInterval(refreshStatus, 500);
    });

    document.querySelector('#chooseFolder').addEventListener('click', async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      button.textContent = '等待選擇……';
      statusBox.textContent = '請在跳出的 Windows 視窗中選擇下載資料夾。';
      try {
        const response = await fetch('/api/choose-folder', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ initial_dir: outputDirInput.value.trim() })
        });
        const data = await response.json();
        statusBox.textContent = data.message;
        if (response.ok && data.path) {
          outputDirInput.value = data.path;
          localStorage.setItem('wnacg-output-dir', data.path);
        }
      } finally {
        button.disabled = false;
        button.textContent = '選擇資料夾';
      }
    });

    document.querySelector('#openFolder').addEventListener('click', async () => {
      const response = await fetch('/api/open-folder', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: outputDirInput.value.trim() })
      });
      const data = await response.json();
      statusBox.textContent = data.message;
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
        self.result_folders: list[str] = []
        self.output_dir = str(DOWNLOAD_DIR)
        self.percent = 0
        self.phase = "idle"
        self.album_current = 0
        self.album_total = 0
        self.image_current = 0
        self.image_total = 0

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            return {
                "state": self.state,
                "message": self.message,
                "logs": list(self.logs),
                "result_folders": list(self.result_folders),
                "output_dir": self.output_dir,
                "percent": self.percent,
                "phase": self.phase,
                "album_current": self.album_current,
                "album_total": self.album_total,
                "image_current": self.image_current,
                "image_total": self.image_total,
            }

    def start(self, album_total: int, output_dir: Path) -> bool:
        with self.lock:
            if self.state == "running":
                return False
            self.state = "running"
            self.message = f"準備下載 {album_total} 本漫畫……"
            self.logs = []
            self.result_folders = []
            self.output_dir = str(output_dir)
            self.percent = 0
            self.phase = "collecting"
            self.album_current = 1 if album_total else 0
            self.album_total = album_total
            self.image_current = 0
            self.image_total = 0
            return True

    def log(self, message: object = "") -> None:
        with self.lock:
            self.logs.append(str(message))

    def progress(
        self,
        album_index: int,
        album_total: int,
        current: int,
        total: int,
        percent: int,
        phase: str,
    ) -> None:
        album_fraction = (percent / 100) if phase == "downloading" else 0
        overall = round(((album_index - 1) + album_fraction) * 100 / album_total)
        with self.lock:
            self.percent = max(0, min(100, overall))
            self.phase = phase
            self.album_current = album_index
            self.album_total = album_total
            self.image_current = current
            self.image_total = total
            if phase == "collecting":
                self.message = f"正在讀取第 {album_index}/{album_total} 本相簿……"
            else:
                self.message = (
                    f"下載中 {self.percent}%：第 {album_index}/{album_total} 本，"
                    f"已完成 {current}/{total} 張。"
                )

    def finish(self, folders: list[Path], failures: list[str]) -> None:
        with self.lock:
            self.result_folders = [str(folder) for folder in folders]
            self.percent = 100
            self.phase = "done"
            self.image_current = self.image_total
            if folders and not failures:
                self.state = "done"
                self.message = f"全部下載完成，共 {len(folders)} 本。位置：{self.output_dir}"
            elif folders:
                self.state = "done"
                self.message = (
                    f"下載完成 {len(folders)} 本，另有 {len(failures)} 本失敗，"
                    "請查看下方紀錄。"
                )
            else:
                self.state = "error"
                self.message = "全部下載失敗，請查看下方紀錄。"

    def fail(self, error: Exception) -> None:
        with self.lock:
            self.state = "error"
            self.phase = "error"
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


def resolve_output_dir(value: str) -> Path:
    if not value.strip():
        return DOWNLOAD_DIR
    path = Path(value.strip()).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path.resolve()


def run_downloads(urls: list[str], output_dir: Path, make_zip: bool) -> None:
    folders: list[Path] = []
    failures: list[str] = []
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        for album_index, url in enumerate(urls, start=1):
            JOB.log(f"\n=== 第 {album_index}/{len(urls)} 本 ===")
            JOB.log(url)

            def progress(current: int, total: int, percent: int, phase: str) -> None:
                JOB.progress(
                    album_index=album_index,
                    album_total=len(urls),
                    current=current,
                    total=total,
                    percent=percent,
                    phase=phase,
                )

            try:
                folder = download_album(
                    url=url,
                    output_root=output_dir,
                    workers=4,
                    make_zip=make_zip,
                    cookie="",
                    delay=0.2,
                    log=JOB.log,
                    progress=progress,
                )
                folders.append(folder)
            except Exception as exc:
                failures.append(f"{url}：{exc}")
                JOB.log(f"這一本下載失敗：{exc}")
        JOB.finish(folders, failures)
    except Exception as exc:
        JOB.fail(exc)


def choose_folder(initial_dir: str) -> str:
    """在本機開啟資料夾選擇視窗；瀏覽器本身無法取得絕對路徑。"""
    initial = resolve_output_dir(initial_dir)
    initial.mkdir(parents=True, exist_ok=True)
    code = (
        "import sys, tkinter as tk\n"
        "from tkinter import filedialog\n"
        "root = tk.Tk()\n"
        "root.withdraw()\n"
        "root.attributes('-topmost', True)\n"
        "path = filedialog.askdirectory(title='選擇漫畫下載位置', initialdir=sys.argv[1])\n"
        "print(path)\n"
        "root.destroy()\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, str(initial)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or "無法開啟資料夾選擇視窗。"
        raise RuntimeError(detail)
    return result.stdout.strip()


class Handler(BaseHTTPRequestHandler):
    server_version = "WnacgDownloader/2.0"

    def log_message(self, format: str, *args: object) -> None:
        return

    def send_json(self, payload: dict[str, object], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8") or "{}")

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
        try:
            payload = self.read_json()
        except Exception as exc:
            self.send_json({"message": f"請求格式錯誤：{exc}"}, status=400)
            return

        if path == "/api/choose-folder":
            try:
                selected = choose_folder(str(payload.get("initial_dir", "")))
            except Exception as exc:
                self.send_json(
                    {
                        "message": (
                            f"無法開啟資料夾選擇視窗：{exc}。"
                            "你也可以直接在下載位置欄位貼上完整路徑。"
                        )
                    },
                    status=500,
                )
                return
            if not selected:
                self.send_json({"message": "已取消選擇資料夾。", "path": ""})
                return
            self.send_json({"message": f"下載位置已設定為：{selected}", "path": selected})
            return

        if path == "/api/open-folder":
            folder = resolve_output_dir(str(payload.get("path", "")))
            folder.mkdir(parents=True, exist_ok=True)
            try:
                if os.name == "nt":
                    os.startfile(folder)  # type: ignore[attr-defined]
                elif shutil.which("xdg-open"):
                    subprocess.Popen(["xdg-open", str(folder)])
                else:
                    raise OSError("這個系統不支援自動開啟資料夾。")
            except Exception as exc:
                self.send_json({"message": f"無法開啟資料夾：{exc}"}, status=500)
                return
            self.send_json({"message": f"已開啟資料夾：{folder}"})
            return

        if path != "/api/download":
            self.send_json({"message": "找不到這個操作。"}, status=404)
            return

        raw_urls = payload.get("urls", [])
        if isinstance(raw_urls, str):
            raw_urls = [raw_urls]
        if not isinstance(raw_urls, list):
            self.send_json({"message": "連結欄位格式錯誤。"}, status=400)
            return

        try:
            urls = list(
                dict.fromkeys(
                    validate_album_url(str(url))
                    for url in raw_urls
                    if str(url).strip()
                )
            )
            if not urls:
                raise ValueError("請至少貼上一個相簿網址。")
            output_dir = resolve_output_dir(str(payload.get("output_dir", "")))
            if output_dir.exists() and not output_dir.is_dir():
                raise ValueError("下載位置不是資料夾，請重新選擇。")
            make_zip = bool(payload.get("zip", False))
        except Exception as exc:
            self.send_json({"message": str(exc)}, status=400)
            return

        if not JOB.start(album_total=len(urls), output_dir=output_dir):
            self.send_json({"message": "已經有下載工作正在進行，請等它完成。"}, status=409)
            return

        thread = threading.Thread(
            target=run_downloads,
            args=(urls, output_dir, make_zip),
            daemon=True,
        )
        thread.start()
        self.send_json({"message": f"下載已開始，共 {len(urls)} 本。"})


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
