#!/usr/bin/env python3
"""
紳士漫畫（wnacg）相簿下載工具

只使用 Python 標準函式庫，不需要另外安裝套件。
用法：
    python wnacg_downloader.py "https://www.wnacg.com/photos-index-aid-412819.html"
    python wnacg_downloader.py --list urls.txt

不帶網址執行時，程式會請你貼上相簿網址。
下載結果預設放在本程式旁邊的 downloads 資料夾。
"""

from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif"}
SKIP_IMAGE_WORDS = (
    "logo", "icon", "avatar", "banner", "advert", "ads", "loading",
    "placeholder", "favicon", "button", "sprite", "qr", "wechat",
)


class PageParser(HTMLParser):
    """收集頁面中的標題、連結與圖片。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.images: list[dict[str, str]] = []
        self.title_parts: list[str] = []
        self.h2_parts: list[str] = []
        self.h1_parts: list[str] = []
        self._in_title = False
        self._in_h2 = False
        self._in_h1 = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key.lower(): (value or "") for key, value in attrs}
        if tag == "a" and data.get("href"):
            self.links.append(html.unescape(data["href"].strip()))
        elif tag == "img":
            self.images.append(data)
        elif tag == "title":
            self._in_title = True
        elif tag == "h2":
            self._in_h2 = True
        elif tag == "h1":
            self._in_h1 = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "h2":
            self._in_h2 = False
        elif tag == "h1":
            self._in_h1 = False
        self._in_h1 = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._in_h2:
            self.h2_parts.append(data)
        if self._in_h1:
            self.h1_parts.append(data)

    @property
    def title(self) -> str:
        for parts in (self.h1_parts, self.h2_parts, self.title_parts):
            text = " ".join("".join(parts).split()).strip()
            if text:
                return text
        return ""


class Downloader:
    def __init__(self, cookie: str = "", delay: float = 0.2) -> None:
        self.cookie = cookie.strip()
        self.delay = max(0.0, delay)
        self.last_status = 0
        self.last_final_url = ""
        self.last_content_type = ""

    def fetch(self, url: str, referer: str = "", retries: int = 3) -> tuple[bytes, str]:
        last_error: Exception | None = None
        for attempt in range(1, retries + 1):
            request = urllib.request.Request(url)
            request.add_header("User-Agent", USER_AGENT)
            request.add_header("Accept", "text/html,application/xhtml+xml,application/json,image/*,*/*;q=0.8")
            request.add_header("Accept-Language", "zh-TW,zh;q=0.9,en;q=0.7")
            if referer:
                request.add_header("Referer", referer)
            if self.cookie:
                request.add_header("Cookie", self.cookie)
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    self.last_status = response.status
                    self.last_final_url = response.geturl()
                    self.last_content_type = response.headers.get_content_type()
                    return response.read(), self.last_content_type
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(min(2 ** attempt, 8))
        raise RuntimeError(f"無法讀取 {url}：{last_error}")

    def fetch_page(self, url: str, referer: str = "") -> tuple[PageParser, str]:
        raw, _ = self.fetch(url, referer=referer)
        text = decode_html(raw)
        parser = PageParser()
        parser.feed(text)
        # 有些頁面會把圖片網址放在 script 裡，補抓一次。
        for image_url in re.findall(
            r"https?://[^\s\"'<>\\]+?\.(?:jpg|jpeg|png|webp|gif|bmp|avif)(?:\?[^\s\"'<>\\]*)?",
            text,
            flags=re.IGNORECASE,
        ):
            parser.images.append({"src": html.unescape(image_url)})
        if self.delay:
            time.sleep(self.delay)
        return parser, text


def decode_html(raw: bytes) -> str:
    for encoding in ("utf-8", "gb18030", "big5"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def clean_title(title: str, fallback: str) -> str:
    title = " ".join(html.unescape(title).split())
    title = re.split(r"\s*[-_|]\s*(?:紳士漫畫|wnacg|WNACG).*$", title)[0].strip()
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title)
    title = title.strip(" .")
    return (title or fallback)[:120].strip(" .") or fallback


def absolute_url(base: str, value: str) -> str:
    value = value.strip()
    if value.startswith("//"):
        return urllib.parse.urljoin(base, value)
    return urllib.parse.urljoin(base, value)


def image_candidates(parser: PageParser, page_url: str) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    for image in parser.images:
        for attr in ("data-original", "data-src", "data-lazy-src", "src"):
            value = image.get(attr, "").strip()
            if not value or value.startswith("data:"):
                continue
            url = absolute_url(page_url, value)
            path = urllib.parse.urlparse(url).path.lower()
            if Path(path).suffix not in IMAGE_EXTENSIONS:
                continue
            if any(word in path for word in SKIP_IMAGE_WORDS):
                continue
            if url not in seen:
                seen.add(url)
                urls.append(url)
            break
    return urls


def choose_main_image(parser: PageParser, page_url: str) -> str | None:
    candidates = image_candidates(parser, page_url)
    if not candidates:
        return None

    def score(url: str) -> tuple[int, int]:
        lower = url.lower()
        value = 0
        if "/data/" in lower:
            value += 50
        if "thumb" in lower or "/t/" in lower:
            value -= 40
        if re.search(r"/\d{3,5}\.(?:jpg|jpeg|png|webp)$", lower):
            value += 20
        return value, len(url)

    return max(candidates, key=score)


def is_view_link(url: str) -> bool:
    path = urllib.parse.urlparse(url).path.lower()
    return bool(
        re.search(r"photos-view(?:-id)?[-/]\d+", path)
        or re.search(r"/view[-/]\d+", path)
        or re.search(r"/g/\d+/\d+/?$", path)
    )


def page_number(url: str) -> int:
    match = re.search(r"(?:page[-_=]?|[-_/]p)(\d+)", url, flags=re.IGNORECASE)
    return int(match.group(1)) if match else 1


def load_firefox_cookies(domain: str) -> tuple[str, int]:
    """讀取本機 Firefox 已保存的指定網域 Cookie（只在本機使用，不輸出內容）。

    使用者先在 Firefox 完成網站驗證後，程式沿用同一份 Cookie，
    避免被年齡驗證頁擋下。找不到時回傳 ("", 0)。
    """
    roots: list[Path] = []
    override = os.environ.get("FIREFOX_PROFILES_DIR", "").strip()
    if override:
        roots.append(Path(override))
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        roots.append(Path(appdata) / "Mozilla" / "Firefox" / "Profiles")
    roots.append(Path.home() / ".mozilla" / "firefox")
    roots.append(Path.home() / "Library" / "Application Support" / "Firefox" / "Profiles")

    cookie_files: list[Path] = []
    for root in roots:
        if root.is_dir():
            cookie_files.extend(root.glob("*/cookies.sqlite"))
            if (root / "cookies.sqlite").is_file():
                cookie_files.append(root / "cookies.sqlite")
    cookie_files.sort(key=lambda path: path.stat().st_mtime, reverse=True)

    cookies: dict[str, str] = {}
    now = time.time()
    for cookie_file in cookie_files:
        temp_path = ""
        try:
            with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as temp:
                temp_path = temp.name
            shutil.copyfile(cookie_file, temp_path)
            connection = sqlite3.connect(f"file:{temp_path}?mode=ro", uri=True)
            try:
                rows = connection.execute(
                    "SELECT name, value, host, expiry FROM moz_cookies WHERE host LIKE ?",
                    (f"%{domain}%",),
                ).fetchall()
            finally:
                connection.close()
        except (OSError, sqlite3.Error):
            continue
        finally:
            if temp_path:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
        for name, value, host, expiry in rows:
            host = str(host or "").lstrip(".").lower()
            if not (host == domain or host.endswith(f".{domain}") or domain.endswith(f".{host}")):
                continue
            try:
                expiry_value = float(expiry or 0)
            except (TypeError, ValueError):
                expiry_value = 0
            # Firefox 的 expiry 是秒；過期的 Cookie 不使用。
            if expiry_value and expiry_value < now:
                continue
            if name and value and name not in cookies:
                cookies[str(name)] = str(value)
        if cookies:
            break

    header = "; ".join(f"{name}={value}" for name, value in cookies.items())
    return header, len(cookies)


def _nhentai_image_urls(media_id: str, page_types: list[str]) -> list[str]:
    extension_by_type = {"j": "jpg", "p": "png", "g": "gif", "w": "webp"}
    return [
        f"https://i.nhentai.net/galleries/{media_id}/{index}.{extension_by_type[page_type]}"
        for index, page_type in enumerate(page_types, start=1)
        if page_type in extension_by_type
    ]


def _parse_nhentai_api_payload(payload: object, fallback_title: str) -> tuple[str, list[str]] | None:
    if not isinstance(payload, dict):
        return None
    for key in ("result", "data", "gallery"):
        nested = payload.get(key)
        if isinstance(nested, dict) and ("media_id" in nested or "images" in nested or "pages" in nested):
            payload = nested
            break

    media_id = str(payload.get("media_id") or "")
    image_urls: list[str] = []

    # API v2：pages 在最上層，每頁有 path（例如 galleries/<media_id>/1.jpg），
    # 圖片網址是 https://i.nhentai.net/<path>。gallery-dl 等專案也是這樣組。
    pages = payload.get("pages")
    if isinstance(pages, list) and pages:
        for index, page in enumerate(pages, start=1):
            if isinstance(page, dict):
                path = str(page.get("path") or page.get("url") or page.get("src") or "").strip()
                if path.startswith(("http://", "https://")):
                    image_urls.append(path)
                elif path:
                    image_urls.append(f"https://i.nhentai.net/{path.lstrip('/')}")
                elif media_id and page.get("t"):
                    image_urls.extend(_nhentai_image_urls(media_id, [str(page["t"])]))
                    # _nhentai_image_urls 從 1 開始編號，修正成目前頁碼。
                    image_urls[-1] = re.sub(r"/\d+\.", f"/{index}.", image_urls[-1], count=1)
            elif isinstance(page, str) and page.strip():
                path = page.strip()
                if path.startswith(("http://", "https://")):
                    image_urls.append(path)
                else:
                    image_urls.append(f"https://i.nhentai.net/{path.lstrip('/')}")

    # API v1：images.pages，每頁只有 t（圖片類型代碼）。
    if not image_urls and media_id:
        images = payload.get("images")
        if isinstance(images, dict):
            v1_pages = images.get("pages")
            if isinstance(v1_pages, list) and v1_pages:
                page_types = [
                    str(page.get("t", "")) for page in v1_pages if isinstance(page, dict)
                ]
                image_urls = _nhentai_image_urls(media_id, page_types)

    if not image_urls:
        return None

    title_data = payload.get("title")
    title = ""
    if isinstance(title_data, dict):
        title = str(
            title_data.get("pretty")
            or title_data.get("english")
            or title_data.get("japanese")
            or ""
        )
    elif isinstance(title_data, str):
        title = title_data
    return clean_title(title, fallback_title), image_urls


def collect_nhentai(downloader: Downloader, album_url: str, log=print) -> tuple[str, list[str]]:
    """解析 nhentai 相簿，優先使用 API，再備援解析 HTML。"""
    parsed_url = urllib.parse.urlparse(album_url)
    gallery_match = re.search(r"/g/(\d+)", parsed_url.path)
    gallery_id = gallery_match.group(1) if gallery_match else "unknown"
    fallback_title = f"nhentai-{gallery_id}"
    origin = f"{parsed_url.scheme}://{parsed_url.netloc}"

    if not downloader.cookie:
        cookie_header, cookie_count = load_firefox_cookies("nhentai.net")
        if cookie_header:
            downloader.cookie = cookie_header
            log(f"已載入 Firefox 的 nhentai Cookie（{cookie_count} 個，內容不會顯示）")
        else:
            log("Firefox 裡找不到 nhentai Cookie；若被年齡驗證擋下，請先在 Firefox 開啟 nhentai 並完成驗證。")

    if gallery_id != "unknown":
        for api_url in (
            f"{origin}/api/v2/galleries/{gallery_id}",
            f"{origin}/api/gallery/{gallery_id}",
        ):
            try:
                log(f"讀取 nhentai API：{api_url}")
                raw, _ = downloader.fetch(api_url, referer=album_url, retries=1)
                payload = json.loads(decode_html(raw))
                parsed = _parse_nhentai_api_payload(payload, fallback_title)
                if parsed:
                    title, image_urls = parsed
                    log(f"API 找到 {len(image_urls)} 張 nhentai 圖片")
                    return title, image_urls
                if isinstance(payload, dict):
                    detail = str(
                        payload.get("detail")
                        or payload.get("error")
                        or payload.get("message")
                        or ""
                    )[:200]
                    keys = ", ".join(sorted(str(key) for key in payload.keys()))[:200]
                    log(f"API 回應裡沒有可用的圖片資料（欄位：{keys or '無'}；訊息：{detail or '無'}），改讀相簿頁。")
                else:
                    log("API 回應裡沒有可用的圖片資料，改讀相簿頁。")
            except Exception as exc:
                log(f"API 讀取失敗（{exc}），改讀相簿頁。")

    log(f"讀取 nhentai 相簿頁：{album_url}")
    parser, raw_text = downloader.fetch_page(album_url, referer=album_url)
    text = (
        html.unescape(raw_text)
        .replace("\\/", "/")
        .replace("\\u0022", '"')
        .replace("&quot;", '"')
    )
    log(
        "相簿頁回應："
        f"HTTP {downloader.last_status or '?'}，"
        f"{len(raw_text)} 字元，標題「{parser.title or '(無)'}」"
    )

    title = ""
    for key in ("pretty", "english", "japanese"):
        match = re.search(rf'"{key}"\s*:\s*"((?:\\.|[^"\\])*)"', text)
        if match:
            try:
                title = json.loads(f'"{match.group(1)}"')
            except json.JSONDecodeError:
                title = match.group(1)
            if title.strip():
                break
    title = clean_title(title or parser.title, fallback_title)

    media_match = re.search(r'"media_id"\s*:\s*"?([0-9]+)"?', text)
    media_id = media_match.group(1) if media_match else ""
    if media_id:
        pages_match = re.search(
            r'"pages"\s*:\s*\[(.*?)\]\s*,\s*"cover"',
            text,
            flags=re.DOTALL,
        )
        page_types = []
        if pages_match:
            page_types = re.findall(r'"t"\s*:\s*"([jpgw])"', pages_match.group(1))
        image_urls = _nhentai_image_urls(media_id, page_types)
        if image_urls:
            log(f"找到 {len(image_urls)} 張 nhentai 圖片")
            return title, image_urls

    thumbnails: dict[int, str] = {}
    for found_media_id, page, extension in re.findall(
        r"(?:https?:)?//[ti]\d*\.nhentai\.net/galleries/(\d+)/(\d+)t\.(jpg|jpeg|png|webp|gif)",
        text,
        flags=re.IGNORECASE,
    ):
        page_number = int(page)
        ext = "jpg" if extension.lower() == "jpeg" else extension.lower()
        thumbnails[page_number] = (
            f"https://i.nhentai.net/galleries/{found_media_id}/{page_number}.{ext}"
        )
    if thumbnails:
        image_urls = [thumbnails[page] for page in sorted(thumbnails)]
        log(f"從縮圖找到 {len(image_urls)} 張 nhentai 圖片")
        return title, image_urls

    view_links: list[str] = []
    seen: set[str] = set()
    for href in parser.links:
        url = absolute_url(album_url, href)
        if is_view_link(url) and url not in seen:
            seen.add(url)
            view_links.append(url)
    view_links.sort(key=lambda url: int(re.search(r"/g/\d+/(\d+)", url).group(1)))
    image_urls = []
    if view_links:
        log(f"找到 {len(view_links)} 個 nhentai 圖片頁，正在取得原圖網址……")
        for index, view_url in enumerate(view_links, start=1):
            try:
                view_parser, _ = downloader.fetch_page(view_url, referer=album_url)
                image_url = choose_main_image(view_parser, view_url)
            except Exception as exc:
                log(f"  [{index}/{len(view_links)}] 讀取失敗：{exc}")
                continue
            if image_url:
                image_urls.append(image_url)
                log(f"  [{index}/{len(view_links)}] 已取得圖片網址")
        if image_urls:
            return title, list(dict.fromkeys(image_urls))

    lowered = text.lower()
    hints = []
    if "cloudflare" in lowered or "verify you are human" in lowered or "just a moment" in lowered:
        hints.append("疑似 Cloudflare 驗證頁")
    if "age verification" in lowered or "are you 18" in lowered or "over 18" in lowered:
        hints.append("疑似年齡驗證頁")
    if "log in" in lowered or "sign in" in lowered:
        hints.append("頁面包含登入提示")
    if downloader.last_final_url and downloader.last_final_url != album_url:
        hints.append(f"被重新導向到 {downloader.last_final_url}")
    hint_text = "；".join(hints) if hints else "頁面中沒有 gallery 資料、縮圖或圖片頁連結"
    log(f"nhentai 解析失敗診斷：{hint_text}")
    log("請先在 Firefox 開啟這個相簿並完成任何驗證，再重新下載；若仍失敗，請把這段紀錄傳給薇薇安。")
    return title, []


def collect_album(downloader: Downloader, album_url: str, log=print) -> tuple[str, list[str]]:
    host = (urllib.parse.urlparse(album_url).hostname or "").lower()
    if host == "nhentai.net" or host.endswith(".nhentai.net"):
        return collect_nhentai(downloader, album_url, log=log)
    album_id_match = re.search(r"aid[-_=](\d+)", album_url, flags=re.IGNORECASE)
    album_id = album_id_match.group(1) if album_id_match else ""
    fallback_title = f"wnacg-{album_id}" if album_id else "manga"

    pending = [album_url]
    visited: set[str] = set()
    view_links: list[str] = []
    seen_views: set[str] = set()
    direct_images: list[str] = []
    seen_images: set[str] = set()
    title = ""

    while pending and len(visited) < 100:
        # 讓分頁依頁碼處理，圖片順序才不會亂掉。
        pending.sort(key=page_number)
        current = pending.pop(0)
        if current in visited:
            continue
        visited.add(current)
        log(f"讀取相簿頁：{current}")
        parser, _ = downloader.fetch_page(current, referer=album_url)
        if not title:
            title = clean_title(parser.title, fallback_title)

        for href in parser.links:
            url = absolute_url(current, href)
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme not in ("http", "https"):
                continue
            if parsed.netloc != urllib.parse.urlparse(album_url).netloc:
                continue
            if is_view_link(url):
                if url not in seen_views:
                    seen_views.add(url)
                    view_links.append(url)
                continue
            looks_like_album_page = "photos-index" in parsed.path.lower()
            same_album = not album_id or f"aid-{album_id}" in url or f"aid={album_id}" in url
            if looks_like_album_page and same_album and url not in visited and url not in pending:
                pending.append(url)

        for image_url in image_candidates(parser, current):
            if image_url not in seen_images:
                seen_images.add(image_url)
                direct_images.append(image_url)

    image_urls: list[str] = []
    if view_links:
        log(f"找到 {len(view_links)} 個圖片頁，正在取得原圖網址……")
        for index, view_url in enumerate(view_links, start=1):
            try:
                parser, _ = downloader.fetch_page(view_url, referer=album_url)
                image_url = choose_main_image(parser, view_url)
            except Exception as exc:  # 單頁失敗時保留進度，繼續其他頁。
                log(f"  [{index}/{len(view_links)}] 讀取失敗：{exc}")
                continue
            if image_url:
                image_urls.append(image_url)
                log(f"  [{index}/{len(view_links)}] 已取得圖片網址")
            else:
                log(f"  [{index}/{len(view_links)}] 找不到圖片")
    else:
        image_urls = direct_images

    # 去除重複網址，但保留原本順序。
    unique_urls = list(dict.fromkeys(image_urls))
    return title or fallback_title, unique_urls


def extension_for(url: str, content_type: str) -> str:
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return ".jpg" if suffix == ".jpeg" else suffix
    guessed = mimetypes.guess_extension(content_type or "") or ".jpg"
    return ".jpg" if guessed == ".jpe" else guessed


def download_one(
    downloader: Downloader,
    index: int,
    total: int,
    url: str,
    folder: Path,
    referer: str,
    log=print,
) -> Path:
    # 先用網址副檔名檢查是否已下載；副檔名不明時下載後再決定。
    guessed_ext = extension_for(url, "")
    existing = folder / f"{index:04d}{guessed_ext}"
    if existing.exists() and existing.stat().st_size > 0:
        log(f"[{index}/{total}] 已存在，跳過：{existing.name}")
        return existing

    raw, content_type = downloader.fetch(url, referer=referer)
    if not raw:
        raise RuntimeError("下載到空檔案")
    ext = extension_for(url, content_type)
    destination = folder / f"{index:04d}{ext}"
    if destination.exists() and destination.stat().st_size > 0:
        log(f"[{index}/{total}] 已存在，跳過：{destination.name}")
        return destination
    temporary = destination.with_suffix(destination.suffix + ".part")
    temporary.write_bytes(raw)
    os.replace(temporary, destination)
    log(f"[{index}/{total}] 完成：{destination.name}（{len(raw) / 1024:.0f} KB）")
    return destination


def download_album(
    url: str,
    output_root: Path,
    workers: int,
    cookie: str,
    delay: float,
    log=print,
    progress=None,
) -> Path:
    downloader = Downloader(cookie=cookie, delay=delay)
    if progress:
        progress(current=0, total=0, percent=0, phase="collecting")
    title, image_urls = collect_album(downloader, url, log=log)
    if not image_urls:
        raise RuntimeError(
            "沒有找到可下載的圖片。網站版面可能已變更，或這個頁面需要登入／通過驗證。"
        )

    folder = output_root / title
    folder.mkdir(parents=True, exist_ok=True)
    log(f"《{title}》共 {len(image_urls)} 張，下載到：{folder}")
    if progress:
        progress(current=0, total=len(image_urls), percent=0, phase="downloading")

    failures: list[str] = []
    completed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures = {
            executor.submit(
                download_one, downloader, index, len(image_urls), image_url, folder, url, log
            ): image_url
            for index, image_url in enumerate(image_urls, start=1)
        }
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                failures.append(f"{futures[future]}：{exc}")
            completed += 1
            if progress:
                progress(
                    current=completed,
                    total=len(image_urls),
                    percent=round(completed * 100 / len(image_urls)),
                    phase="downloading",
                )

    if failures:
        log("以下圖片下載失敗，重新執行同一指令可續傳：")
        for failure in failures:
            log(f"- {failure}")

    return folder


def main() -> int:
    parser = argparse.ArgumentParser(description="下載 wnacg／nhentai 相簿圖片")
    parser.add_argument("urls", nargs="*", help="相簿網址，可一次貼多個")
    parser.add_argument("--list", dest="list_file", help="包含多個相簿網址的文字檔")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent / "downloads"),
        help="下載根目錄（預設：程式旁邊的 downloads）",
    )
    parser.add_argument("--workers", type=int, default=4, help="同時下載數量（預設 4）")
    parser.add_argument("--delay", type=float, default=0.2, help="讀取頁面間隔秒數")
    parser.add_argument(
        "--cookie",
        default="",
        help="選填：你自己登入後取得的 Cookie 字串；一般公開相簿不需要",
    )
    args = parser.parse_args()

    urls = list(args.urls)
    if args.list_file:
        lines = Path(args.list_file).read_text(encoding="utf-8-sig").splitlines()
        urls.extend(line.strip() for line in lines if line.strip() and not line.startswith("#"))
    if not urls:
        entered = input("請貼上紳士漫畫相簿網址：").strip()
        if entered:
            urls.append(entered)
    if not urls:
        print("沒有輸入網址。", file=sys.stderr)
        return 2

    output_root = Path(args.out).expanduser()
    output_root.mkdir(parents=True, exist_ok=True)
    failed = 0
    for url in urls:
        try:
            folder = download_album(
                url=url,
                output_root=output_root,
                workers=args.workers,
                cookie=args.cookie,
                delay=args.delay,
            )
            print(f"\n完成：{folder}")
        except Exception as exc:
            failed += 1
            print(f"\n下載失敗：{url}\n原因：{exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
