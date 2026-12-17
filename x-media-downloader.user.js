// ==UserScript==
// @name         X 圖片影片下載按鈕（Twitter / X）
// @namespace    wnacg-downloader
// @version      1.0.1
// @description  在 X（Twitter）貼文的圖片和影片上加「⬇ 下載」按鈕，圖片抓原圖，影片抓最高畫質 MP4
// @match        *://x.com/*
// @match        *://twitter.com/*
// @grant        GM_xmlhttpRequest
// @connect      pbs.twimg.com
// @connect      video.twimg.com
// @connect      cdn.syndication.twimg.com
// @run-at       document-start
// ==/UserScript==

(function () {
  'use strict';

  // X 的影片不是直接掛在 <video> 上，頁面拿到的常常是 blob: 連結，
  // 真正的 MP4 藏在 X 抓貼文資料的回應裡（video_info.variants）。
  // 這裡攔截 fetch / XHR，把每則貼文的影片 MP4 連結先記下來，
  // 按下載鈕時直接抓最高畫質那條來存。
  const videoMap = new Map(); // tweetId -> [{url, bitrate}]

  function walk(obj, tweetId) {
    if (!obj || typeof obj !== 'object') return;
    if (Array.isArray(obj)) { obj.forEach((item) => walk(item, tweetId)); return; }
    if (obj.video_info && Array.isArray(obj.video_info.variants)) {
      const mp4s = obj.video_info.variants
        .filter((v) => v && v.content_type === 'video/mp4' && v.url)
        .sort((a, b) => (b.bitrate || 0) - (a.bitrate || 0));
      if (mp4s.length) {
        const id = tweetId || obj.id_str || '';
        if (id) videoMap.set(String(id), mp4s);
        // 沒有推文 ID 也先留著，給同頁唯一一支影片用
        videoMap.set('__last__', mp4s);
      }
    }
    if (obj.media && Array.isArray(obj.media)) {
      obj.media.forEach((m) => walk(m, obj.id_str || tweetId));
    }
    Object.values(obj).forEach((v) => walk(v, tweetId));
  }

  function sniffText(text) {
    try {
      const data = JSON.parse(text);
      walk(data, '');
    } catch (e) { /* 不是 JSON 就跳過 */ }
  }

  const origFetch = window.fetch;
  window.fetch = function (...args) {
    return origFetch.apply(this, args).then((res) => {
      try {
        const clone = res.clone();
        clone.text().then(sniffText).catch(() => {});
      } catch (e) {}
      return res;
    });
  };

  const origOpen = XMLHttpRequest.prototype.open;
  const origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (method, url) {
    this._xdl_url = String(url || '');
    return origOpen.apply(this, arguments);
  };
  XMLHttpRequest.prototype.send = function (...args) {
    this.addEventListener('load', function () {
      try {
        if (typeof this.responseText === 'string' && this.responseText) sniffText(this.responseText);
      } catch (e) {}
    });
    return origSend.apply(this, args);
  };

  const style = document.createElement('style');
  style.textContent = `
    .xdl-btn { position: absolute; z-index: 100; top: 8px; right: 8px;
      padding: 6px 10px; border: 0; border-radius: 999px; cursor: pointer;
      font-size: 13px; font-weight: 800; color: #fff;
      background: rgba(15, 20, 25, .85); box-shadow: 0 4px 14px rgba(0,0,0,.4); }
    .xdl-btn:hover { background: #1d9bf0; }
    .xdl-bar-btn { display: inline-flex; align-items: center; gap: 4px;
      padding: 6px 10px; border: 0; border-radius: 999px; cursor: pointer;
      font-size: 13px; font-weight: 800; color: #1d9bf0; background: transparent; }
    .xdl-bar-btn:hover { background: rgba(29, 155, 240, .15); }
    .xdl-toast { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%);
      z-index: 2147483647; padding: 10px 16px; border-radius: 999px; color: #fff;
      background: rgba(15, 20, 25, .95); font: 14px system-ui, sans-serif;
      opacity: 0; pointer-events: none; transition: opacity .2s; }
    .xdl-toast.show { opacity: 1; }
  `;
  document.documentElement.appendChild(style);

  const toastBox = document.createElement('div');
  toastBox.className = 'xdl-toast';
  document.documentElement.appendChild(toastBox);
  let toastTimer = null;
  function toast(msg) {
    toastBox.textContent = msg;
    toastBox.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastBox.classList.remove('show'), 3000);
  }

  function tweetIdOf(article) {
    const link = article.querySelector('a[href*="/status/"]');
    const m = link && link.href.match(/\/status\/(\d+)/);
    return m ? m[1] : '';
  }

  function downloadBlob(url, filename) {
    toast('下載中……');
    GM_xmlhttpRequest({
      method: 'GET',
      url,
      responseType: 'blob',
      onload(res) {
        if (res.status < 200 || res.status >= 300 || !res.response) {
          toast('下載失敗，試試按住圖片另存新檔。');
          return;
        }
        const blobUrl = URL.createObjectURL(res.response);
        const a = document.createElement('a');
        a.href = blobUrl;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
        toast('已開始下載：' + filename);
      },
      onerror() { toast('下載失敗，可能是 X 擋住了直接抓取。'); },
    });
  }

  function origImageUrl(src) {
    try {
      const u = new URL(src, location.href);
      if (!u.hostname.includes('pbs.twimg.com')) return src;
      u.searchParams.set('name', 'orig');
      return u.href;
    } catch (e) { return src; }
  }

  function extOf(url, fallback) {
    const m = String(url).match(/\.([a-z0-9]+)(?:[?#]|$)/i);
    return m ? m[1].toLowerCase() : fallback;
  }

  function downloadImage(img, article, index) {
    const id = tweetIdOf(article) || 'x';
    const url = origImageUrl(img.currentSrc || img.src);
    downloadBlob(url, `${id}_${index + 1}.${extOf(url, 'jpg')}`);
  }

  function downloadVideo(article) {
    const id = tweetIdOf(article);
    const variants = (id && videoMap.get(id)) || videoMap.get('__last__');
    if (variants && variants.length) {
      downloadBlob(variants[0].url, `${id || 'x'}.mp4`);
      return;
    }
    // 還沒攔截到影片連結：通常是剛滑到、X 還沒回傳資料，
    // 讓影片播幾秒再按一次；同時提示備援做法。
    toast('還沒抓到影片連結，先讓影片播幾秒再按一次。');
  }

  function addButton(container, label, onClick) {
    if (container.querySelector(':scope > .xdl-btn')) return;
    const cs = getComputedStyle(container);
    if (cs.position === 'static') container.style.position = 'relative';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'xdl-btn';
    btn.textContent = label;
    btn.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); onClick(); });
    container.appendChild(btn);
  }

  function downloadAll(article) {
    const imgs = [...article.querySelectorAll('[data-testid="tweetPhoto"] img')];
    const video = article.querySelector('video');
    if (video) { downloadVideo(article); return; }
    if (imgs.length === 1) { downloadImage(imgs[0], article, 0); return; }
    if (imgs.length > 1) {
      imgs.forEach((img, i) => setTimeout(() => downloadImage(img, article, i), i * 400));
      return;
    }
    toast('這則貼文沒找到圖片或影片。');
  }

  function scan() {
    document.querySelectorAll('article[data-testid="tweet"], article').forEach((article) => {
      if (!article.querySelector('a[href*="/status/"]')) return;
      // 圖片：每張圖一個按鈕
      article.querySelectorAll('[data-testid="tweetPhoto"] img').forEach((img, i) => {
        const box = img.closest('[data-testid="tweetPhoto"]') || img.parentElement;
        if (box) addButton(box, '⬇ 圖片', () => downloadImage(img, article, i));
      });
      // 影片 / GIF：一個按鈕（影片縮圖也包在 tweetPhoto 裡，上面已有圖片鈕就不再重疊）
      const video = article.querySelector('video');
      if (video) {
        const box = video.closest('[data-testid="videoPlayer"]')
          || video.closest('div[role="group"]')
          || video.parentElement;
        if (box && !box.querySelector(':scope > .xdl-btn')) addButton(box, '⬇ 影片', () => downloadVideo(article));
      }
      // 保底：在貼文下方按讚／分享那排也加一個「⬇ 下載」鈕，媒體上的按鈕被 X 蓋住時還看得到
      const bars = [...article.querySelectorAll('div[role="group"]')].filter((g) => g.querySelector('[data-testid="like"], [data-testid="reply"]'));
      const bar = bars[bars.length - 1];
      if (bar && !bar.querySelector('.xdl-bar-btn')) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'xdl-bar-btn';
        btn.textContent = '⬇ 下載';
        btn.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); downloadAll(article); });
        bar.appendChild(btn);
      }
    });
  }

  const observer = new MutationObserver(() => scan());
  observer.observe(document.documentElement, { childList: true, subtree: true });
  scan();
  setInterval(scan, 2000);
})();
