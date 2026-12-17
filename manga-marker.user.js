// ==UserScript==
// @name         漫畫標記器（射了／不想看）
// @namespace    manga-marker
// @version      1.2.0
// @description  在 wnacg / nhentai 列表封面標記「射了」或「不想看」，獨立運作，不連下載器
// @match        *://*.wnacg.com/*
// @match        *://nhentai.net/*
// @match        *://*.nhentai.net/*
// @grant        GM_getValue
// @grant        GM_setValue
// @run-at       document-idle
// ==/UserScript==

(function () {
  'use strict';

  const STORAGE_KEY = 'manga-marks-v1';
  const STATES = {
    done: { label: '✓ 射了', next: 'skip' },
    skip: { label: '✕ 不想看', next: '' },
  };

  function loadMarks() {
    try {
      const marks = JSON.parse(GM_getValue(STORAGE_KEY, '{}'));
      return marks && typeof marks === 'object' && !Array.isArray(marks) ? marks : {};
    } catch (error) {
      return {};
    }
  }

  function saveMarks(marks) {
    GM_setValue(STORAGE_KEY, JSON.stringify(marks));
  }

  // 用「網站:相簿ID」當鑰匙，不受標題或網址參數影響。
  function albumKey(url) {
    try {
      const parsed = new URL(url, location.href);
      const host = parsed.hostname.toLowerCase();
      if (host === 'nhentai.net' || host.endsWith('.nhentai.net')) {
        const match = parsed.pathname.match(/^\/g\/(\d+)\/?$/);
        return match ? `nhentai:${match[1]}` : '';
      }
      if (host === 'wnacg.com' || host.endsWith('.wnacg.com')) {
        const match = parsed.href.match(/photos-index-aid-(\d+)/) || parsed.href.match(/aid[-_=](\d+)/);
        return match ? `wnacg:${match[1]}` : '';
      }
      return '';
    } catch (error) {
      return '';
    }
  }

  const style = document.createElement('style');
  style.textContent = `
    .manga-mark-badge { position: absolute; top: 6px; left: 6px; z-index: 9999;
      border: 0; border-radius: 999px; padding: 3px 10px; cursor: pointer;
      font: 700 12px/1.5 "Microsoft JhengHei", system-ui, sans-serif; color: #fff;
      background: rgba(20, 14, 28, .72); opacity: 0; transition: opacity .15s ease;
      box-shadow: 0 4px 14px rgba(0,0,0,.35); }
    a:hover > .manga-mark-badge, .manga-mark-badge.marked { opacity: 1; }
    .manga-mark-badge.done { background: #16a34a; }
    .manga-mark-badge.skip { background: #57534e; }
    img.manga-mark-skip { filter: grayscale(1) brightness(.55); opacity: .55; }
    img.manga-mark-done { filter: brightness(.82); }
    #manga-marker-panel { position: fixed; left: 18px; bottom: 18px; z-index: 2147483647;
      font-family: "Microsoft JhengHei", system-ui, sans-serif; }
    #manga-marker-panel button { cursor: pointer; border: 0; border-radius: 999px;
      padding: 9px 15px; font-weight: 800; color: #fff;
      background: linear-gradient(135deg, #16a34a, #0f766e);
      box-shadow: 0 10px 28px rgba(0,0,0,.35); }
    #manga-marker-panel .panel { display: none; width: min(380px, calc(100vw - 36px));
      margin-bottom: 10px; padding: 16px; border-radius: 18px; color: #f0fdf4;
      background: rgba(18, 28, 24, .97); border: 1px solid rgba(255,255,255,.18);
      box-shadow: 0 20px 55px rgba(0,0,0,.45); }
    #manga-marker-panel.open .panel { display: block; }
    #manga-marker-panel h3 { margin: 0 0 8px; font-size: 16px; }
    #manga-marker-panel p { margin: 0 0 10px; color: #bbf7d0; font-size: 13px; line-height: 1.6; }
    #manga-marker-panel textarea { width: 100%; box-sizing: border-box; min-height: 76px;
      border-radius: 12px; border: 1px solid #2f5d4a; background: #0b1512; color: #fff;
      padding: 10px; font-size: 13px; }
    #manga-marker-panel .row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
    #manga-marker-panel .row button { padding: 8px 13px; font-size: 13px; }
    #manga-marker-panel .secondary { background: #1f352c; border: 1px solid #2f5d4a; }
    #manga-marker-detail { position: fixed; right: 18px; top: 76px; z-index: 2147483647;
      border: 0; border-radius: 999px; padding: 10px 16px; cursor: pointer;
      font: 800 14px/1.5 "Microsoft JhengHei", system-ui, sans-serif; color: #fff;
      background: rgba(20, 14, 28, .88); box-shadow: 0 10px 28px rgba(0,0,0,.4); }
    #manga-marker-detail.done { background: #16a34a; }
    #manga-marker-detail.skip { background: #57534e; }
  `;
  document.head.appendChild(style);

  function applyBadge(badge, img, state) {
    badge.className = `manga-mark-badge${state ? ` marked ${state}` : ''}`;
    badge.textContent = state ? STATES[state].label : '＋ 標記';
    badge.title = state
      ? `目前：${STATES[state].label}，點一下切換`
      : '點一下標記為「射了」，再點切換「不想看」，第三次取消';
    if (img) {
      img.classList.toggle('manga-mark-skip', state === 'skip');
      img.classList.toggle('manga-mark-done', state === 'done');
    }
  }

  function renderDetailButton() {
    const btn = document.getElementById('manga-marker-detail');
    if (!btn) return;
    const key = btn.dataset.key;
    const state = loadMarks()[key] || '';
    btn.className = state || '';
    btn.id = 'manga-marker-detail';
    btn.textContent = state ? STATES[state].label : '＋ 標記這本';
    btn.title = state ? `目前：${STATES[state].label}，點一下切換` : '點一下標記為「射了」';
  }

  function cycleMark(key, badge, img) {
    const marks = loadMarks();
    const current = marks[key] || '';
    const next = current ? STATES[current].next : 'done';
    if (next) marks[key] = next;
    else delete marks[key];
    saveMarks(marks);
    // 同一本可能在頁面出現多次，全部同步更新。
    document.querySelectorAll(`.manga-mark-badge[data-key="${key}"]`).forEach((item) => {
      const anchor = item.closest('a');
      applyBadge(item, anchor ? anchor.querySelector('img') : null, next);
    });
    renderDetailButton();
    renderPanel();
  }

  // 相簿內頁：網址本身就是相簿連結，右上角放一個固定標記按鈕，
  // 不用回列表頁也能直接標這本。
  function setupDetailButton() {
    const key = albumKey(location.href);
    if (!key || document.getElementById('manga-marker-detail')) return;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.id = 'manga-marker-detail';
    btn.dataset.key = key;
    btn.addEventListener('click', () => cycleMark(key, null, null));
    document.body.appendChild(btn);
    renderDetailButton();
  }

  function scan() {
    const marks = loadMarks();
    document.querySelectorAll('a[href]').forEach((anchor) => {
      const img = anchor.querySelector('img');
      if (!img) return;
      const key = albumKey(anchor.href);
      if (!key) return;
      let badge = anchor.querySelector(':scope > .manga-mark-badge');
      if (!badge) {
        if (getComputedStyle(anchor).position === 'static') {
          anchor.style.position = 'relative';
        }
        anchor.style.display = anchor.style.display || 'block';
        badge = document.createElement('button');
        badge.type = 'button';
        badge.dataset.key = key;
        badge.addEventListener('click', (event) => {
          event.preventDefault();
          event.stopPropagation();
          cycleMark(key, badge, img);
        });
        anchor.appendChild(badge);
      }
      applyBadge(badge, img, marks[key] || '');
    });
  }

  // 左下角小面板：統計、匯入舊紀錄、匯出備份、清空。
  const root = document.createElement('div');
  root.id = 'manga-marker-panel';
  root.innerHTML = `
    <section class="panel">
      <h3>漫畫標記器</h3>
      <p class="summary"></p>
      <p>在封面上點標籤切換：＋ 標記 → ✓ 射了 → ✕ 不想看 → 取消。<br>
      匯入舊紀錄：貼上網址清單（一行一個）會標記為「射了」；貼上匯出的 JSON 會完整還原。</p>
      <div class="row">
        <button type="button" class="bulk-done">本頁全部射了</button>
        <button type="button" class="bulk-skip secondary">本頁全部不想看</button>
        <button type="button" class="bulk-clear secondary">清除本頁標記</button>
      </div>
      <textarea placeholder="貼上要匯入的網址或 JSON"></textarea>
      <div class="row">
        <button type="button" class="import">匯入</button>
        <button type="button" class="export secondary">複製備份 JSON</button>
        <button type="button" class="clear secondary">清空全部標記</button>
      </div>
      <p class="message"></p>
    </section>
    <button type="button" class="toggle"></button>
  `;
  document.body.appendChild(root);

  function counts() {
    const marks = loadMarks();
    let done = 0;
    let skip = 0;
    Object.values(marks).forEach((state) => {
      if (state === 'done') done += 1;
      if (state === 'skip') skip += 1;
    });
    return { done, skip };
  }

  function renderPanel(message = '') {
    const { done, skip } = counts();
    root.querySelector('.toggle').textContent = `✓ 標記（射了 ${done}／不想看 ${skip}）`;
    root.querySelector('.summary').textContent = `目前共標記 ${done + skip} 本：射了 ${done} 本，不想看 ${skip} 本。`;
    if (message) root.querySelector('.message').textContent = message;
  }

  root.querySelector('.toggle').addEventListener('click', () => {
    root.classList.toggle('open');
    renderPanel();
  });

  function pageKeys() {
    const keys = new Set();
    document.querySelectorAll('a[href]').forEach((anchor) => {
      if (!anchor.querySelector('img')) return;
      const key = albumKey(anchor.href);
      if (key) keys.add(key);
    });
    return [...keys];
  }

  function bulkMark(state) {
    const keys = pageKeys();
    if (!keys.length) {
      renderPanel('這一頁找不到可以標記的漫畫封面。');
      return;
    }
    const marks = loadMarks();
    keys.forEach((key) => {
      if (state) marks[key] = state;
      else delete marks[key];
    });
    saveMarks(marks);
    scan();
    const label = state ? STATES[state].label : '清除標記';
    renderPanel(`本頁 ${keys.length} 本已批次處理：${label}。`);
  }

  root.querySelector('.bulk-done').addEventListener('click', () => bulkMark('done'));
  root.querySelector('.bulk-skip').addEventListener('click', () => bulkMark('skip'));
  root.querySelector('.bulk-clear').addEventListener('click', () => bulkMark(''));

  root.querySelector('.import').addEventListener('click', () => {
    const text = root.querySelector('textarea').value.trim();
    if (!text) {
      renderPanel('請先貼上要匯入的內容。');
      return;
    }
    const marks = loadMarks();
    let added = 0;
    try {
      const parsed = JSON.parse(text);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        Object.entries(parsed).forEach(([key, state]) => {
          if ((state === 'done' || state === 'skip') && /^(wnacg|nhentai):\d+$/.test(key)) {
            if (marks[key] !== state) added += 1;
            marks[key] = state;
          }
        });
      } else {
        throw new Error('not an object');
      }
    } catch (error) {
      text.split(/\s+/).forEach((token) => {
        const key = albumKey(token) || (/^(wnacg|nhentai):\d+$/.test(token) ? token : '');
        if (key && marks[key] !== 'done') {
          marks[key] = 'done';
          added += 1;
        }
      });
    }
    saveMarks(marks);
    scan();
    renderPanel(`匯入完成，新增或更新 ${added} 本。`);
  });

  root.querySelector('.export').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(loadMarks(), null, 2));
      renderPanel('備份 JSON 已複製，貼到記事本存起來即可。');
    } catch (error) {
      root.querySelector('textarea').value = JSON.stringify(loadMarks(), null, 2);
      renderPanel('自動複製失敗，備份已放進上方文字框，請手動複製。');
    }
  });

  root.querySelector('.clear').addEventListener('click', () => {
    saveMarks({});
    scan();
    renderPanel('全部標記已清空。');
  });

  let scanTimer = null;
  const observer = new MutationObserver(() => {
    clearTimeout(scanTimer);
    scanTimer = setTimeout(scan, 250);
  });
  observer.observe(document.body, { childList: true, subtree: true });

  scan();
  setupDetailButton();
  renderPanel();
})();
