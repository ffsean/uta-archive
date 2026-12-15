/* UtaArchive — 純靜態、無建置。資料：data/songs.csv · covers.csv · vtubers.csv */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const DATA = "./data/", PAGE = 60, FALLBACK_LEN = 300; // 歌枠最後一首沒填 end 時，最多播 5 分鐘
const LS = { pl: "uta.pl.v2", q: "uta.queue.v2", cur: "uta.cur.v2", theme: "uta.theme", video: "uta.video" };
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} }
};
const collator = new Intl.Collator("ja");

/* ---------- 工具 ---------- */
function parseCSV(text) {
  text = text.replace(/^﻿/, "");
  const rows = []; let row = [], f = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c; }
    else if (c === '"') q = true;
    else if (c === ",") { row.push(f); f = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(f); f = ""; rows.push(row); row = []; }
    else f += c;
  }
  if (f !== "" || row.length) { row.push(f); rows.push(row); }
  const head = (rows.shift() || []).map(s => s.trim());
  return rows.filter(r => r.some(x => x.trim() !== "")).map(r => Object.fromEntries(head.map((k, i) => [k, (r[i] ?? "").trim()])));
}
function parseTime(s) {
  s = (s || "").trim(); if (!s) return null;
  if (/^\d+$/.test(s)) return +s;
  let m = s.match(/^(?:(\d+):)?(\d{1,2}):(\d{1,2})$/);
  if (m) return (+m[1] || 0) * 3600 + +m[2] * 60 + +m[3];
  m = s.match(/^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$/i);
  return m && (m[1] || m[2] || m[3]) ? (+m[1] || 0) * 3600 + (+m[2] || 0) * 60 + (+m[3] || 0) : null;
}
function parseVideo(v) {
  v = (v || "").trim();
  if (/^[\w-]{11}$/.test(v)) return { id: v, t: null };
  try {
    const u = new URL(v); let id = u.searchParams.get("v");
    if (!id) { const m = u.pathname.match(/^\/(?:live|shorts|embed)\/([\w-]{11})/); id = m ? m[1] : u.hostname === "youtu.be" ? u.pathname.slice(1, 12) : null; }
    return id && /^[\w-]{11}$/.test(id) ? { id, t: parseTime(u.searchParams.get("t") || u.searchParams.get("start")) } : null;
  } catch { return null; }
}
const hira = s => s.replace(/[ァ-ヶ]/g, c => String.fromCharCode(c.charCodeAt(0) - 96));
const norm = s => hira((s || "").normalize("NFKC").toLowerCase()).replace(/\s+/g, "");
const fmt = n => { n = Math.max(0, n | 0); const h = n / 3600 | 0, m = (n / 60 | 0) % 60, s = n % 60, p = x => String(x).padStart(2, "0"); return h ? `${h}:${p(m)}:${p(s)}` : `${m}:${p(s)}`; };
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeColor = c => /^#[0-9a-f]{3,8}$/i.test(c || "") ? c : "#9ba2af";
const dot = c => `<span class="dot" style="background:${safeColor(c)}"></span>`;
const ytUrl = s => `https://www.youtube.com/watch?v=${s.video}${s.start ? "&t=" + s.start + "s" : ""}`;
const uid = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random()));
let toastT; function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("show"); clearTimeout(toastT); toastT = setTimeout(() => el.classList.remove("show"), 2400); }

/* ---------- 資料模型 ---------- */
const M = { vts: new Map(), lives: [], covers: [], byId: new Map(), catalog: [], streams: [], streamBy: new Map(), vtStat: new Map(), bad: 0 };

async function csv(name, optional) {
  const r = await fetch(DATA + name, { cache: "no-cache" });
  if (!r.ok) { if (optional) return []; throw new Error(`${name} (${r.status})`); }
  return parseCSV(await r.text());
}
function toSongs(rows, kind) {
  const raw = [];
  for (const r of rows) {
    const v = parseVideo(r.video);
    if (!v || !r.title) { M.bad++; continue; }
    raw.push({ r, vid: v.id, start: parseTime(r.start) ?? v.t ?? 0, end: parseTime(r.end) });
  }
  const g = new Map();
  for (const s of raw) (g.get(s.vid) ?? g.set(s.vid, []).get(s.vid)).push(s);
  if (kind === "live") for (const a of g.values()) { // end 留空 → 同影片下一首的開始時間
    a.sort((x, y) => x.start - y.start);
    a.forEach((s, i) => { if (s.end == null) { const n = a.slice(i + 1).find(x => x.start > s.start); s.end = n ? n.start : null; } });
  }
  return raw.map(({ r, vid, start, end }) => {
    const v = M.vts.get(r.vtuber), vtName = v ? v.name : r.vtuber || "(未指定)";
    return {
      id: (kind === "cover" ? "c~" : "") + `${vid}@${start}`, kind, date: r.date || "", stream: r.stream_title || "", title: r.title, artist: r.artist || "",
      vt: r.vtuber, vtName, color: v?.color, video: vid, start, end, note: r.note || "", ok: /^(y|1|true|o)/i.test(r.verified || ""),
      hay: norm([r.title, r.artist, vtName, v?.reading, r.stream_title, r.note].join(" "))
    };
  });
}
function buildModel(vts, lives, covers) {
  M.vts = new Map(vts.map(v => [v.id, v])); M.bad = 0;
  M.lives = toSongs(lives, "live"); M.covers = toSongs(covers, "cover");
  M.byId = new Map([...M.lives, ...M.covers].map(s => [s.id, s]));
  // 曲目：同曲名＋原唱合併
  const cat = new Map();
  for (const s of M.lives) {
    const k = norm(s.title) + "\u0001" + norm(s.artist);
    (cat.get(k) ?? cat.set(k, { title: s.title, artist: s.artist, versions: [], vts: new Set() }).get(k)).versions.push(s);
  }
  M.catalog = [...cat.values()].map((c, n) => {
    c.versions.sort((a, b) => b.date.localeCompare(a.date) || a.start - b.start);
    c.vts = new Set(c.versions.map(v => v.vt)); c.n = n; c.latest = c.versions[0].date;
    c.hay = norm(c.title + " " + c.artist + " " + c.versions.map(v => v.vtName).join(" "));
    return c;
  });
  // 歌枠：依影片分組
  const st = new Map();
  for (const s of M.lives) (st.get(s.video) ?? st.set(s.video, { video: s.video, date: s.date, stream: s.stream, vt: s.vt, vtName: s.vtName, color: s.color, songs: [] }).get(s.video)).songs.push(s);
  M.streams = [...st.values()];
  for (const x of M.streams) { x.songs.sort((a, b) => a.start - b.start); x.hay = norm([x.stream, x.vtName, x.date, ...x.songs.map(s => s.title + s.artist)].join(" ")); }
  M.streamBy = st;
  // 歌手統計
  M.vtStat = new Map();
  for (const x of M.streams) for (const s of x.songs) {
    const a = M.vtStat.get(s.vt) ?? M.vtStat.set(s.vt, { songs: 0, streams: new Set() }).get(s.vt);
    a.songs++; a.streams.add(x.video);
  }
}

/* ---------- 狀態與路由 ---------- */
const S = { page: "home", f: {}, shown: PAGE, queue: store.get(LS.q, []), cur: store.get(LS.cur, null), playing: false, ready: false };
const PAGES = ["home", "performances", "songs", "covers", "singers", "playlists"];
const DEF_SORT = { performances: "date-desc", songs: "title", covers: "date-desc", singers: "songs" };
const playlists = () => store.get(LS.pl, []);
const savePl = v => store.set(LS.pl, v);

function route() {
  const [p, qs] = (location.hash.slice(1) || "home").split("?"); const params = new URLSearchParams(qs || "");
  S.page = PAGES.includes(p) ? p : "home";
  S.f = { q: "", vt: params.get("vt") || "", sort: DEF_SORT[S.page] || "", ok: false, all: false };
  S.shown = PAGE; render(); window.scrollTo(0, 0);
}

/* ---------- 共用元件 ---------- */
const empty = (icon, title, desc, action = "") => `<div class="empty"><div class="empty-icon">${icon}</div><strong>${title}</strong><p>${desc}</p>${action ? `<div style="margin-top:17px">${action}</div>` : ""}</div>`;
const header = (k, t, d) => `<div class="eyebrow">${k}</div><h1 class="page-title">${t}</h1><p class="lead">${d}</p>`;
const NODATA = empty("♫", "還沒有資料", "請在 <code>data/songs.csv</code> 加入曲目（README 有說明；也可用 <code>scripts/import_timestamps.py</code> 一次貼上整場時間軸）。");

function songRow(s, o = {}) {
  const sub = o.tl
    ? [esc(s.artist || "原唱未填"), s.note && esc(s.note)].filter(Boolean).join(" ・ ")
    : [esc(s.artist || "原唱未填"), `${dot(s.color)}${esc(s.vtName)}`, esc(s.date), s.stream && esc(s.stream), s.kind === "live" && s.start ? fmt(s.start) : ""].filter(Boolean).join(" ・ ");
  return `<article class="song-row${o.tl ? " timed" : ""}" data-sid="${esc(s.id)}">
    <div class="song-icon${o.tl ? " time" : ""}">${o.tl ? fmt(s.start) : "♫"}</div>
    <div><div class="song-title">${esc(s.title)}${s.ok ? '<span class="badge">已校對</span>' : ""}</div><div class="song-sub">${sub}</div></div>
    <div class="row-actions"><button class="small-btn" data-act="play" data-sid="${esc(s.id)}" aria-label="播放 ${esc(s.title)}">▶</button><button class="small-btn detail-btn" data-act="enq" data-sid="${esc(s.id)}" title="加入佇列">佇列</button><button class="small-btn" data-act="add" data-sid="${esc(s.id)}" title="加入播放清單">＋</button></div></article>`;
}
const groupBtns = ids => `<button class="small-btn" data-act="playgroup" data-ids="${ids}">▶ 全部</button><button class="small-btn" data-act="addgroup" data-ids="${ids}" title="全部加入播放清單">＋</button>`;
function streamCard(x) {
  const ids = x.songs.map(s => s.id).join(" ");
  return `<details class="stream" data-lazy="st:${esc(x.video)}"><summary><div class="sum-main"><div class="song-title">${esc(x.stream || "(未填直播標題)")}</div><div class="song-sub">${dot(x.color)}${esc(x.vtName)} ・ ${esc(x.date)} ・ ${x.songs.length} 首</div></div><div class="row-actions">${groupBtns(ids)}</div></summary><div class="tl" data-ctx></div></details>`;
}
function catalogCard(c) {
  const ids = c.versions.map(s => s.id).join(" ");
  return `<details class="stream" data-lazy="cat:${c.n}"><summary><div class="sum-main"><div class="song-title">${esc(c.title)}</div><div class="song-sub">${esc(c.artist || "原唱未填")} ・ 唱過 ${c.versions.length} 次 ・ ${c.vts.size} 位歌手</div></div><div class="row-actions">${groupBtns(ids)}</div></summary><div class="tl" data-ctx></div></details>`;
}
function fillLazy(d) {
  const tl = $(".tl", d); if (!tl || tl.dataset.f) return; tl.dataset.f = 1;
  const [k, v] = d.dataset.lazy.split(/:(.*)/s);
  if (k === "st") { const x = M.streamBy.get(v); tl.innerHTML = `<div class="tl-head"><span>${esc(x.vtName)} ・ ${esc(x.date)}</span><a class="small-btn" href="https://www.youtube.com/watch?v=${x.video}" target="_blank" rel="noopener">在 YouTube 開啟 ↗</a></div>` + x.songs.map(s => songRow(s, { tl: true })).join(""); }
  else { const c = M.catalog[+v]; tl.innerHTML = c.versions.map(s => songRow(s)).join(""); }
  markNow();
}
document.addEventListener("toggle", e => { if (e.target.matches?.("details[data-lazy]") && e.target.open) fillLazy(e.target); }, true);

/* ---------- 頁面 ---------- */
function toolbar({ sorts, vt = true, ok = true, extra = "" }) {
  const f = S.f;
  const vtOpts = [...M.vts.values()].filter(v => M.vtStat.has(v.id) || v.id === f.vt).sort((a, b) => collator.compare(a.reading || a.name, b.reading || b.name));
  return `<div class="toolbar"><input id="q" class="field" type="search" placeholder="搜尋 曲名・原唱・歌手・直播標題・讀音" value="${esc(f.q)}" autocomplete="off">
    ${vt ? `<select id="fvt"><option value="">全部歌手</option>${vtOpts.map(v => `<option value="${esc(v.id)}"${v.id === f.vt ? " selected" : ""}>${esc(v.name)}</option>`).join("")}</select>` : ""}
    <select id="fsort">${sorts.map(([k, l]) => `<option value="${k}"${f.sort === k ? " selected" : ""}>${l}</option>`).join("")}</select>${extra}
    ${ok ? `<label class="chk"><input type="checkbox" id="fok"${f.ok ? " checked" : ""}> 只看已校對</label>` : ""}</div>`;
}
const pageShell = (head, tb) => `${head}${tb}<div class="section-head"><div><h2>結果</h2><p id="count"></p></div></div><div id="results"></div>`;

function pageData() { // 回傳 {items, card, count, flat}
  const f = S.f, q = norm(f.q), pg = S.page, ok = s => !f.ok || s.ok;
  if (pg === "performances") {
    let a = M.streams.filter(x => (!q || x.hay.includes(q)) && (!f.vt || x.songs.some(s => s.vt === f.vt)) && (!f.ok || x.songs.every(s => s.ok)));
    a.sort(f.sort === "date-asc" ? (x, y) => x.date.localeCompare(y.date) : f.sort === "vt" ? (x, y) => collator.compare(x.vtName, y.vtName) || y.date.localeCompare(x.date) : (x, y) => y.date.localeCompare(x.date));
    return { items: a, card: streamCard, unit: "場" };
  }
  if (pg === "songs") {
    let a = M.catalog.filter(c => (!q || c.hay.includes(q)) && (!f.vt || c.vts.has(f.vt)) && (!f.ok || c.versions.some(ok)));
    const by = { title: (x, y) => collator.compare(x.title, y.title), artist: (x, y) => collator.compare(x.artist, y.artist) || collator.compare(x.title, y.title), count: (x, y) => y.versions.length - x.versions.length || collator.compare(x.title, y.title), recent: (x, y) => y.latest.localeCompare(x.latest) };
    a.sort(by[f.sort] || by.title);
    return { items: a, card: catalogCard, unit: "首" };
  }
  if (pg === "covers") {
    let a = M.covers.filter(s => (!q || s.hay.includes(q)) && (!f.vt || s.vt === f.vt) && ok(s));
    a.sort(f.sort === "date-asc" ? (x, y) => x.date.localeCompare(y.date) : f.sort === "title" ? (x, y) => collator.compare(x.title, y.title) : (x, y) => y.date.localeCompare(x.date));
    return { items: a, card: s => songRow(s), unit: "首", flat: true };
  }
  // singers
  let a = [...M.vts.values()].filter(v => (f.all || M.vtStat.has(v.id)) && (!q || norm(v.name + " " + (v.reading || "")).includes(q)));
  a.sort(f.sort === "name" ? (x, y) => collator.compare(x.reading || x.name, y.reading || y.name) : (x, y) => (M.vtStat.get(y.id)?.songs || 0) - (M.vtStat.get(x.id)?.songs || 0) || collator.compare(x.reading || x.name, y.reading || y.name));
  return { items: a, card: singerCard, unit: "位", grid: true };
}
function singerCard(v) {
  const st = M.vtStat.get(v.id), n = st?.songs || 0, off = n ? "" : " off";
  return `<div class="playlist-card"><h3>${dot(v.color)}${esc(v.name)}</h3><p>${esc(v.reading || "　")}${v.note ? " ・ " + esc(v.note) : ""}</p><div class="card-foot"><span class="pill">${n} 首 ・ ${st?.streams.size || 0} 場</span><div class="row-actions"><a class="small-btn${off}" href="#songs?vt=${encodeURIComponent(v.id)}">曲目</a><a class="small-btn${off}" href="#performances?vt=${encodeURIComponent(v.id)}">歌枠</a></div></div></div>`;
}
function renderResults() {
  const d = pageData(), box = $("#results"); if (!box) return;
  $("#count").textContent = `${d.items.length} ${d.unit}`;
  if (!d.items.length) { box.innerHTML = (M.lives.length + M.covers.length || S.page === "singers") ? empty("⌕", "沒有符合的資料", "換個關鍵字，或放寬篩選條件。") : NODATA; return; }
  const part = d.items.slice(0, S.shown).map(d.card).join("");
  box.innerHTML = `<div class="${d.grid ? "grid-cards" : "stack"}"${d.flat ? " data-ctx" : ""}>${part}</div>` +
    (S.shown < d.items.length ? `<div class="more-wrap"><button class="btn" data-act="more">顯示更多（${S.shown}/${d.items.length}）</button></div>` : "");
  markNow();
}

function renderHome() {
  const recent = [...M.streams].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 5), pls = playlists();
  return `<section class="hero"><div class="eyebrow">MY VTUBER KARAOKE ARCHIVE</div><h1>從歌枠出發，<br>收藏每一首喜歡的歌。</h1><p>手動整理的歌枠曲庫：每首歌都記錄了影片與時間軸，按下 ▶ 就從那一段開始唱。</p><div class="hero-actions"><a class="btn primary" href="#songs">瀏覽曲目　→</a><a class="btn" href="#performances">歌枠一覽</a></div></section>
  <div class="stats"><div class="stat-card"><strong>${M.lives.length}</strong><span>演唱紀錄</span></div><div class="stat-card"><strong>${M.catalog.length}</strong><span>不重複曲目</span></div><div class="stat-card"><strong>${M.streams.length}</strong><span>歌枠場次</span></div><div class="stat-card"><strong>${M.vtStat.size}</strong><span>有資料的歌手</span></div></div>
  <div class="section-head"><div><h2>最近的歌枠</h2><p>依日期排序</p></div><a class="btn" href="#performances">查看全部</a></div>
  ${recent.length ? `<div class="stack">${recent.map(streamCard).join("")}</div>` : NODATA}
  <div class="section-head"><div><h2>我的播放清單</h2><p>保存在這個瀏覽器；可在「播放清單」頁匯出備份</p></div><a class="btn" href="#playlists">管理</a></div>
  ${pls.length ? playlistCards(pls) : empty("♫", "還沒有播放清單", "按曲目旁的 ＋ 就能建立第一份。")}`;
}
const playlistCards = pls => `<div class="grid-cards">${pls.map(p => `<article class="playlist-card"><h3>${esc(p.name)}</h3><p>${esc(p.description || "尚無描述")}</p><div class="card-foot"><span class="pill">${p.songs.length} 曲</span><button class="small-btn" data-act="openpl" data-id="${esc(p.id)}">開啟 →</button></div></article>`).join("")}</div>`;
function renderPlaylists() {
  const pls = playlists();
  return `${header("YOUR COLLECTION", "播放清單", "建立自己的歌曲集合、調整順序並連續播放。清單只存在這個瀏覽器，請定期匯出備份。")}
  <div class="section-head"><div><h2>我的播放清單</h2><p>${pls.length} 份</p></div><div class="row-actions"><button class="btn primary" data-act="newpl">＋ 新增</button><button class="btn" data-act="impl">匯入</button><button class="btn" data-act="expall">全部匯出</button></div></div>
  ${pls.length ? playlistCards(pls) : empty("♫", "還沒有播放清單", "建立新的播放清單，把喜歡的歌收集在一起。", `<button class="btn primary" data-act="newpl">建立播放清單</button>`)}`;
}
function render() {
  $$(".tabs a").forEach(a => a.classList.toggle("active", a.dataset.page === S.page));
  const app = $("#app"), p = S.page;
  if (p === "home") app.innerHTML = renderHome();
  else if (p === "playlists") app.innerHTML = renderPlaylists();
  else {
    const sorts = { performances: [["date-desc", "日期 新→舊"], ["date-asc", "日期 舊→新"], ["vt", "歌手"]], songs: [["title", "曲名"], ["artist", "原唱"], ["count", "演唱次數"], ["recent", "最近演唱"]], covers: [["date-desc", "日期 新→舊"], ["date-asc", "日期 舊→新"], ["title", "曲名"]], singers: [["songs", "歌曲數"], ["name", "名稱"]] }[p];
    const head = { performances: header("KARAOKE ARCHIVE", "歌枠一覽", "每一場歌枠都有時間軸；展開後可以整場播放或挑一首。"), songs: header("MUSIC LIBRARY", "曲目", "同一首歌的所有演唱版本合併在一起，展開就能比較不同人的版本。"), covers: header("COVER SONGS", "翻唱", "歌ってみた等翻唱作品（data/covers.csv）。"), singers: header("SINGERS", "歌手", "預設只顯示已有資料的歌手。") }[p];
    app.innerHTML = pageShell(head, toolbar({ sorts, vt: p !== "singers", ok: p !== "singers", extra: p === "singers" ? `<label class="chk"><input type="checkbox" id="fall"${S.f.all ? " checked" : ""}> 顯示尚無歌曲的歌手（${M.vts.size}）</label>` : "" }));
    renderResults();
  }
  markNow();
}

/* ---------- 對話框 ---------- */
let onSubmit = null;
function modal(html, submit) {
  const root = $("#modalRoot"); onSubmit = submit || null;
  root.innerHTML = `<div class="modal-backdrop"><form class="modal" novalidate>${html}</form></div>`; return root;
}
const closeModal = () => { $("#modalRoot").innerHTML = ""; onSubmit = null; };
$("#modalRoot").addEventListener("submit", e => { e.preventDefault(); onSubmit?.(new FormData(e.target)); });
$("#modalRoot").addEventListener("click", e => { if (e.target.classList.contains("modal-backdrop") || e.target.closest("[data-close]")) closeModal(); });
const actions = (label, extra = "") => `<div class="modal-actions">${extra}<button type="button" class="btn" data-close>取消</button><button class="btn primary" type="submit">${label}</button></div>`;

function newPlaylist(songIds = [], then) {
  modal(`<h2>建立播放清單</h2><label>名稱</label><input class="field" name="name" required maxlength="60" placeholder="例如：深夜歌回" autofocus><label>簡介（選填）</label><textarea name="description" rows="2"></textarea>${actions("建立")}`, fd => {
    const name = (fd.get("name") || "").trim(); if (!name) return toast("請輸入名稱");
    const p = { id: uid(), name, description: (fd.get("description") || "").trim(), songs: [...new Set(songIds)], createdAt: new Date().toISOString() };
    savePl([...playlists(), p]); closeModal(); toast(songIds.length ? `已建立並加入 ${p.songs.length} 首` : "已建立"); if (S.page === "playlists" || S.page === "home") render(); then?.(p);
  });
}
function addToPlaylist(ids) {
  ids = ids.filter(id => M.byId.has(id)); if (!ids.length) return;
  const pls = playlists(); if (!pls.length) return newPlaylist(ids);
  modal(`<h2>加入播放清單（${ids.length} 首）</h2>${pls.map((p, i) => `<label class="radio"><input type="radio" name="pl" value="${esc(p.id)}"${i === 0 ? " checked" : ""}> ${esc(p.name)}（${p.songs.length} 曲）</label>`).join("")}<label>或建立新清單</label><input class="field" name="new" maxlength="60" placeholder="輸入名稱則改為建立新清單">${actions("加入")}`, fd => {
    const nn = (fd.get("new") || "").trim();
    if (nn) { savePl([...pls, { id: uid(), name: nn, description: "", songs: [...new Set(ids)], createdAt: new Date().toISOString() }]); closeModal(); toast("已建立並加入"); }
    else { const p = pls.find(x => x.id === fd.get("pl")); if (!p) return; const before = p.songs.length; for (const id of ids) if (!p.songs.includes(id)) p.songs.push(id); savePl(pls); closeModal(); toast(`已加入 ${p.songs.length - before} 首（重複的略過）`); }
    if (S.page === "playlists") render();
  });
}
function openPlaylist(id) {
  const pls = playlists(), p = pls.find(x => x.id === id); if (!p) return;
  const rows = p.songs.map((sid, i) => {
    const s = M.byId.get(sid);
    const tools = `<div class="row-actions">${M.byId.has(sid) ? `<button type="button" class="small-btn" data-act="play" data-sid="${esc(sid)}" aria-label="播放">▶</button>` : ""}<button type="button" class="small-btn" data-act="plup" data-i="${i}" aria-label="上移">↑</button><button type="button" class="small-btn" data-act="pldown" data-i="${i}" aria-label="下移">↓</button><button type="button" class="small-btn" data-act="plrm" data-i="${i}">移除</button></div>`;
    return s ? `<article class="song-row" data-sid="${esc(sid)}"><div class="song-icon">${i + 1}</div><div><div class="song-title">${esc(s.title)}</div><div class="song-sub">${esc(s.artist)} ・ ${esc(s.vtName)} ・ ${esc(s.date)}</div></div>${tools}</article>`
      : `<article class="song-row"><div class="song-icon">${i + 1}</div><div><div class="song-title">（資料中已找不到）</div><div class="song-sub">${esc(sid)}</div></div>${tools}</article>`;
  }).join("");
  const root = modal(`<h2>${esc(p.name)}</h2><p class="note">${esc(p.description || "")}</p><div class="modal-actions left" data-pl="${esc(id)}"><button type="button" class="btn primary" data-act="plplay">▶ 播放全部</button><button type="button" class="btn" data-act="plexp">匯出</button><button type="button" class="btn" data-act="pldel">刪除清單</button></div>${p.songs.length ? `<div class="song-list stack" data-ctx>${rows}</div>` : '<p class="note">這份清單還沒有歌曲。到「曲目」或「歌枠一覽」按 ＋ 加入。</p>'}<div class="modal-actions"><button type="button" class="btn" data-close>關閉</button></div>`);
  root.firstElementChild.dataset.pl = id; markNow();
}
const plId = t => t.closest("[data-pl]")?.dataset.pl;
function movePl(id, i, d) { const pls = playlists(), p = pls.find(x => x.id === id), j = i + d; if (!p || j < 0 || j >= p.songs.length) return; [p.songs[i], p.songs[j]] = [p.songs[j], p.songs[i]]; savePl(pls); openPlaylist(id); }
const stamp = () => new Date().toISOString().slice(0, 10).replace(/-/g, "");
function download(name, obj) { const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([JSON.stringify(obj, null, 1)], { type: "application/json" })), download: name.replace(/[\\/:*?"<>|]/g, "_") }); document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 3000); }

/* ---------- 播放器 ---------- */
let yt = null, pending = null, errRun = 0;
const tag = Object.assign(document.createElement("script"), { src: "https://www.youtube.com/iframe_api", onerror: () => toast("無法載入 YouTube 播放器（離線或被擋？）") });
document.head.appendChild(tag);
window.onYouTubeIframeAPIReady = () => {
  yt = new YT.Player("ytplayer", {
    width: "100%", height: "100%", playerVars: { playsinline: 1, rel: 0 },
    events: {
      onReady() { S.ready = true; if (pending) { const p = pending; pending = null; load(p); } },
      onStateChange(e) {
        const st = YT.PlayerState;
        if (e.data === st.PLAYING) { S.playing = true; errRun = 0; } else if (e.data === st.PAUSED) S.playing = false;
        else if (e.data === st.ENDED) { S.playing = false; next(true); }
        syncDock();
      },
      onError() { if (++errRun >= Math.max(1, S.queue.length)) { toast("影片都無法播放"); S.playing = false; syncDock(); return; } toast("這支影片無法播放（可能禁止嵌入），已跳過"); setTimeout(() => next(true), 600); }
    }
  });
};
function load(id) {
  const s = M.byId.get(id); if (!s) return;
  const o = { videoId: s.video, startSeconds: s.start }, end = s.end ?? (s.kind === "live" ? s.start + FALLBACK_LEN : null);
  if (end) o.endSeconds = end; yt.loadVideoById(o);
}
function playId(id) {
  const s = M.byId.get(id); if (!s) return;
  S.cur = id; store.set(LS.cur, id); syncDock();
  if (S.ready) load(id); else { pending = id; if (!tag.isConnected) toast("播放器尚未載入"); }
  if ("mediaSession" in navigator) { try { navigator.mediaSession.metadata = new MediaMetadata({ title: s.title, artist: `${s.artist} / ${s.vtName}` }); } catch {} }
}
function setQueue(ids, start) {
  ids = ids.filter(id => M.byId.has(id)); if (!ids.length) return;
  S.queue = ids; store.set(LS.q, ids); playId(start && ids.includes(start) ? start : ids[0]);
}
function next(auto) {
  const i = S.queue.indexOf(S.cur);
  if (i >= 0 && i + 1 < S.queue.length) playId(S.queue[i + 1]);
  else if (S.queue.length && i < 0) playId(S.queue[0]);
  else if (auto) { S.playing = false; syncDock(); toast("已播完佇列"); }
}
function prev() { const i = S.queue.indexOf(S.cur); if (i > 0) playId(S.queue[i - 1]); else if (S.queue.length && S.ready && yt) load(S.cur ?? S.queue[0]); }
function enqueue(ids) {
  let n = 0; for (const id of ids) if (M.byId.has(id) && !S.queue.includes(id)) { S.queue.push(id); n++; }
  store.set(LS.q, S.queue); syncDock(); toast(n ? `已加入佇列 ${n} 首` : "已在佇列中");
}
function markNow() { $$(".song-row[data-sid]").forEach(el => el.classList.toggle("now", el.dataset.sid === S.cur)); }
function syncDock() {
  const s = M.byId.get(S.cur);
  $("#nowTitle").textContent = s ? s.title : "尚未播放";
  $("#nowSub").textContent = s ? [s.artist, s.vtName].filter(Boolean).join(" ・ ") : "從列表按 ▶ 開始";
  $("#playBtn").textContent = S.playing ? "⏸" : "▶";
  $("#queueCount").textContent = `${S.queue.length} 首`;
  $("#queueList").innerHTML = S.queue.length ? S.queue.map((id, i) => { const x = M.byId.get(id); return x ? `<li class="q-item${id === S.cur ? " now" : ""}" data-act="qplay" data-sid="${esc(id)}"><div><span class="t">${esc(x.title)}</span><small>${esc(x.artist)} ・ ${esc(x.vtName)}</small></div><button class="small-btn" data-act="qrm" data-i="${i}" aria-label="移除">✕</button></li>` : ""; }).join("") : `<li class="note">佇列是空的</li>`;
  markNow();
}
function togglePlay() {
  if (!S.cur && S.queue.length) return playId(S.queue[0]);
  if (!S.ready || !yt) return toast("播放器尚未就緒");
  S.playing ? yt.pauseVideo() : yt.playVideo();
}
function setVideoPane(on) { $("#videoPane").classList.toggle("off", !on); store.set(LS.video, on); }

/* ---------- 事件 ---------- */
const ids = t => (t.dataset.ids || "").split(" ").filter(Boolean);
const ACTS = {
  play(t) { const ctx = t.closest("[data-ctx]"), list = ctx ? $$(".song-row[data-sid]", ctx).map(x => x.dataset.sid) : [t.dataset.sid]; setQueue(list, t.dataset.sid); },
  enq(t) { enqueue([t.dataset.sid]); },
  add(t) { addToPlaylist([t.dataset.sid]); },
  playgroup(t) { setQueue(ids(t)); },
  addgroup(t) { addToPlaylist(ids(t)); },
  more() { S.shown += PAGE; renderResults(); },
  newpl() { newPlaylist(); },
  openpl(t) { openPlaylist(t.dataset.id); },
  plplay(t) { const p = playlists().find(x => x.id === plId(t)); if (p) { closeModal(); setQueue(p.songs); } },
  pldel(t) { const id = plId(t), p = playlists().find(x => x.id === id); if (p && confirm(`刪除「${p.name}」？`)) { savePl(playlists().filter(x => x.id !== id)); closeModal(); toast("已刪除"); render(); } },
  plrm(t) { const id = plId(t), pls = playlists(), p = pls.find(x => x.id === id); p.songs.splice(+t.dataset.i, 1); savePl(pls); openPlaylist(id); },
  plup(t) { movePl(plId(t), +t.dataset.i, -1); }, pldown(t) { movePl(plId(t), +t.dataset.i, 1); },
  plexp(t) { const p = playlists().find(x => x.id === plId(t)); if (p) download(`uta-playlist-${stamp()}.json`, { app: "uta-archive", v: 2, playlists: [p] }); },
  expall() { download(`uta-playlists-${stamp()}.json`, { app: "uta-archive", v: 2, playlists: playlists() }); },
  impl() { $("#plFile").click(); },
  qplay(t) { playId(t.dataset.sid); },
  qrm(t, e) { e.stopPropagation(); S.queue.splice(+t.dataset.i, 1); store.set(LS.q, S.queue); syncDock(); },
  qclear() { S.queue = []; store.set(LS.q, []); syncDock(); },
  qshuffle() { const cur = S.cur, a = S.queue.filter(x => x !== cur); for (let i = a.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0; [a[i], a[j]] = [a[j], a[i]]; } S.queue = S.queue.includes(cur) ? [cur, ...a] : a; store.set(LS.q, S.queue); syncDock(); },
  qsave() { if (!S.queue.length) return toast("佇列是空的"); newPlaylist(S.queue); }
};
document.addEventListener("click", e => {
  const t = e.target.closest("[data-act]"); if (!t) return;
  if (t.closest("summary")) e.preventDefault();
  ACTS[t.dataset.act]?.(t, e);
});
$("#plFile").addEventListener("change", async e => {
  try {
    const d = JSON.parse(await e.target.files[0].text()); const inc = Array.isArray(d.playlists) ? d.playlists : [];
    const cur = playlists(); let n = 0;
    for (const p of inc) { if (!p || !p.name || !Array.isArray(p.songs)) continue; const i = cur.findIndex(x => x.id === p.id); const rec = { id: p.id || uid(), name: String(p.name), description: String(p.description || ""), songs: p.songs.map(String), createdAt: p.createdAt || new Date().toISOString() }; if (i >= 0) cur[i] = rec; else cur.push(rec); n++; }
    savePl(cur); toast(`已匯入 ${n} 份清單`); render();
  } catch { toast("匯入失敗：檔案格式不對"); }
  e.target.value = "";
});
let deb;
const app = $("#app");
app.addEventListener("input", e => {
  if (e.target.id === "q") { clearTimeout(deb); deb = setTimeout(() => { S.f.q = e.target.value; S.shown = PAGE; renderResults(); }, 150); }
});
app.addEventListener("change", e => {
  const id = e.target.id, f = S.f;
  if (id === "fvt") f.vt = e.target.value; else if (id === "fsort") f.sort = e.target.value; else if (id === "fok") f.ok = e.target.checked; else if (id === "fall") f.all = e.target.checked; else return;
  S.shown = PAGE; renderResults();
});
$("#prevBtn").onclick = prev; $("#nextBtn").onclick = () => next(false); $("#playBtn").onclick = togglePlay;
$("#videoBtn").onclick = () => setVideoPane($("#videoPane").classList.contains("off"));
$("#queueToggle").onclick = () => { $("#queuePanel").hidden = !$("#queuePanel").hidden; };
$("#queueClose").onclick = () => { $("#queuePanel").hidden = true; };
const light = store.get(LS.theme, null) ? store.get(LS.theme) === "light" : matchMedia("(prefers-color-scheme: light)").matches;
document.body.classList.toggle("light", light);
$("#themeBtn").onclick = () => { const l = document.body.classList.toggle("light"); store.set(LS.theme, l ? "light" : "dark"); };
$("#aboutBtn").onclick = () => modal(`<h2>關於</h2><p class="note">個人整理的歌枠曲庫。資料在 <code>data/*.csv</code>，只使用 YouTube 官方內嵌播放器，不儲存任何影音。<br>快捷：<code>/</code> 聚焦搜尋。</p><div class="modal-actions"><button type="button" class="btn" data-close>關閉</button></div>`);
document.addEventListener("keydown", e => { if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && $("#q")) { e.preventDefault(); $("#q").focus(); } if (e.key === "Escape") closeModal(); });
window.addEventListener("hashchange", route);
setVideoPane(store.get(LS.video, true));

/* ---------- 啟動 ---------- */
try {
  const files = await fetch(DATA + "index.json", { cache: "no-cache" }).then(r => r.ok ? r.json() : ["songs.csv"]).catch(() => ["songs.csv"]);
  const [vts, covers, ...parts] = await Promise.all([csv("vtubers.csv"), csv("covers.csv", true), ...files.map(f => csv(f, true))]);
  const lives = parts.flat();
  buildModel(vts, lives, covers);
  S.queue = S.queue.filter(id => M.byId.has(id));
  if (!M.byId.has(S.cur)) S.cur = null;
  if (M.bad) console.warn(`${M.bad} 列因影片或曲名無效被略過（請跑 scripts/validate.py）`);
  route(); syncDock();
  if ("mediaSession" in navigator) { const h = (a, f) => { try { navigator.mediaSession.setActionHandler(a, f); } catch {} }; h("nexttrack", () => next(false)); h("previoustrack", prev); h("play", togglePlay); h("pause", togglePlay); }
} catch (err) {
  app.innerHTML = empty("!", "資料讀取失敗", `${esc(err.message)}<br>請透過 http 伺服器開啟（<code>python3 -m http.server</code>），不要直接雙擊 index.html。`);
}
