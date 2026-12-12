// ==UserScript==
// @name         漫畫連結收集器（wnacg / nhentai）
// @namespace    wnacg-downloader
// @version      1.0.0
// @description  瀏覽時收集 wnacg / nhentai 相簿連結，收集夠了再一次送到本機下載器
// @match        *://*.wnacg.com/*
// @match        *://nhentai.net/*
// @match        *://*.nhentai.net/*
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_xmlhttpRequest
// @connect      127.0.0.1
// @run-at       document-idle
// ==/UserScript==

(function () {
  'use strict';

  const DOWNLOADER = 'http://127.0.0.1:8765';
  const STORAGE_KEY = 'collected-album-urls';

  function loadList() {
    try {
      const list = JSON.parse(GM_getValue(STORAGE_KEY, '[]'));
      return Array.isArray(list) ? list : [];
    } catch (error) {
      return [];
    }
  }

  function saveList(list) {
    GM_setValue(STORAGE_KEY, JSON.stringify(list));
  }

  function normalize(url) {
    try {
      const parsed = new URL(url, location.href);
      parsed.hash = '';
      return parsed.href;
    } catch (error) {
      return '';
    }
  }

  function isAlbumUrl(url) {
    try {
      const parsed = new URL(url, location.href);
      const host = parsed.hostname.toLowerCase();
      if (host === 'nhentai.net' || host.endsWith('.nhentai.net')) {
        return /^\/g\/\d+\/?$/.test(parsed.pathname);
      }
      if (host === 'wnacg.com' || host.endsWith('.wnacg.com')) {
        return /photos-index-aid-\d+/.test(parsed.pathname) || /aid[-_=]\d+/.test(parsed.href);
      }
      return false;
    } catch (error) {
      return false;
    }
  }

  function addUrl(url) {
    const normalized = normalize(url);
    if (!normalized || !isAlbumUrl(normalized)) {
      toast('這不是相簿頁連結，沒有加入清單。');
      return false;
    }
    const list = loadList();
    if (list.includes(normalized)) {
      toast(`已經在清單裡了（共 ${list.length} 本）。`);
      return false;
    }
    list.push(normalized);
    saveList(list);
    render();
    toast(`已加入收集清單（共 ${list.length} 本）。`);
    return true;
  }

  function removeUrl(url) {
    saveList(loadList().filter((item) => item !== url));
    render();
  }

  function sendToDownloader() {
    const list = loadList();
    if (!list.length) {
      toast('收集清單是空的。');
      return;
    }
    GM_xmlhttpRequest({
      method: 'POST',
      url: `${DOWNLOADER}/api/queue`,
      headers: { 'Content-Type': 'application/json' },
      data: JSON.stringify({ urls: list }),
      timeout: 5000,
      onload(response) {
        if (response.status >= 200 && response.status < 300) {
          toast('已送到下載器，正在開啟……');
          window.open(`${DOWNLOADER}/`, '_blank');
        } else {
          toast('下載器回應異常，請確認 start_web.bat 已啟動。');
        }
      },
      onerror() {
        toast('連不到下載器。請先執行 start_web.bat，再按一次送出；清單會保留。');
      },
      ontimeout() {
        toast('連不到下載器。請先執行 start_web.bat，再按一次送出；清單會保留。');
      },
    });
  }

  const style = document.createElement('style');
  style.textContent = `
    #album-collector { position: fixed; right: 18px; bottom: 18px; z-index: 2147483647;
      font-family: "Microsoft JhengHei", system-ui, sans-serif; }
    #album-collector button { cursor: pointer; border: 0; border-radius: 999px;
      padding: 10px 16px; font-weight: 800; color: #fff;
      background: linear-gradient(135deg, #ff5fa2, #a855f7);
      box-shadow: 0 10px 28px rgba(0,0,0,.35); }
    #album-collector .panel { display: none; width: min(430px, calc(100vw - 36px));
      margin-bottom: 10px; padding: 16px; border-radius: 18px; color: #fff7fb;
      background: rgba(28,18,36,.97); border: 1px solid rgba(255,255,255,.18);
      box-shadow: 0 20px 55px rgba(0,0,0,.45); }
    #album-collector.open .panel { display: block; }
    #album-collector h3 { margin: 0 0 8px; font-size: 17px; }
    #album-collector .hint { margin: 0 0 10px; color: #d9c7d6; font-size: 13px; line-height: 1.6; }
    #album-collector ol { margin: 0 0 12px; padding-left: 22px; max-height: 260px; overflow: auto;
      font-size: 13px; line-height: 1.65; word-break: break-all; }
    #album-collector .row { display: flex; flex-wrap: wrap; gap: 8px; }
    #album-collector .row button { padding: 8px 13px; font-size: 13px; }
    #album-collector .secondary { background: #34253f; border: 1px solid #6d4b68; }
    #album-collector .remove { padding: 1px 8px; margin-left: 6px; font-size: 12px;
      background: #2a1b33; border: 1px solid #6d4b68; }
    #album-collector-toast { position: fixed; right: 18px; bottom: 76px; z-index: 2147483647;
      max-width: min(430px, calc(100vw - 36px)); padding: 11px 15px; border-radius: 14px;
      color: #fff; background: rgba(28,18,36,.96); border: 1px solid rgba(255,255,255,.2);
      font-family: "Microsoft JhengHei", system-ui, sans-serif; font-size: 14px;
      opacity: 0; pointer-events: none; transition: opacity .2s ease; }
    #album-collector-toast.show { opacity: 1; }
  `;
  document.head.appendChild(style);

  const root = document.createElement('div');
  root.id = 'album-collector';
  root.innerHTML = `
    <section class="panel">
      <h3>收集清單 <span class="count"></span></h3>
      <p class="hint">在相簿頁按「加入目前相簿」；在列表頁可按住 Alt 點相簿連結直接加入。收集夠了，按「送到下載器」。</p>
      <ol class="list"></ol>
      <div class="row">
        <button type="button" class="add-current">＋ 加入目前相簿</button>
        <button type="button" class="send">送到下載器</button>
        <button type="button" class="copy secondary">複製全部</button>
        <button type="button" class="clear secondary">清空</button>
      </div>
    </section>
    <button type="button" class="toggle"></button>
  `;
  document.body.appendChild(root);

  const toastBox = document.createElement('div');
  toastBox.id = 'album-collector-toast';
  document.body.appendChild(toastBox);
  let toastTimer = null;
  function toast(message) {
    toastBox.textContent = message;
    toastBox.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastBox.classList.remove('show'), 3200);
  }

  function render() {
    const list = loadList();
    root.querySelector('.toggle').textContent = `👑 收集清單（${list.length}）`;
    root.querySelector('.count').textContent = `（${list.length} 本）`;
    const ol = root.querySelector('.list');
    ol.innerHTML = '';
    if (!list.length) {
      const item = document.createElement('li');
      item.textContent = '尚未收集任何相簿。';
      ol.appendChild(item);
      return;
    }
    list.forEach((url) => {
      const item = document.createElement('li');
      item.textContent = url;
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'remove';
      remove.textContent = '移除';
      remove.addEventListener('click', () => removeUrl(url));
      item.appendChild(remove);
      ol.appendChild(item);
    });
  }

  root.querySelector('.toggle').addEventListener('click', () => {
    root.classList.toggle('open');
    render();
  });
  root.querySelector('.add-current').addEventListener('click', () => addUrl(location.href));
  root.querySelector('.send').addEventListener('click', sendToDownloader);
  root.querySelector('.copy').addEventListener('click', async () => {
    const list = loadList();
    if (!list.length) {
      toast('收集清單是空的。');
      return;
    }
    try {
      await navigator.clipboard.writeText(list.join('\n'));
      toast(`已複製 ${list.length} 個連結，可直接貼到下載器欄位。`);
    } catch (error) {
      toast('複製失敗，請改用「送到下載器」。');
    }
  });
  root.querySelector('.clear').addEventListener('click', () => {
    saveList([]);
    render();
    toast('收集清單已清空。');
  });

  document.addEventListener('click', (event) => {
    if (!event.altKey) return;
    const anchor = event.target.closest && event.target.closest('a[href]');
    if (!anchor || !isAlbumUrl(anchor.href)) return;
    event.preventDefault();
    event.stopPropagation();
    addUrl(anchor.href);
  }, true);

  render();
})();
