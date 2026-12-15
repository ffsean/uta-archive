#!/usr/bin/env python3
"""把「每位歌手一個分頁」的歌單試算表（Google 試算表匯出的 xlsx）轉成 data/songs/<vtuber_id>.csv。
用法:
  python3 scripts/import_xlsx.py 雲端硬碟歌單.xlsx [--map "分頁名=vtuber_id" ...] [--out data/songs] [--report import-report]
可處理三種常見排法（逐列自動判斷）:
  A. 備考欄是 =HYPERLINK("https://www.youtube.com/watch?v=ID&t=240s","00:04:00")
  B. 有 timestamp 欄 + video_id 欄
  C. 混合（時間在 備考、連結在後面的欄）
轉不出「影片+開始時間」的列不會進 songs，會寫到 --report/<id>_unresolved.csv 供手動補。
"""
import argparse, csv, datetime as dt, pathlib, re, sys, unicodedata, collections
import openpyxl

ap = argparse.ArgumentParser()
ap.add_argument("xlsx"); ap.add_argument("--map", action="append", default=[])
ap.add_argument("--out", default="data/songs"); ap.add_argument("--report", default="import-report")
ap.add_argument("--vtubers", default="data/vtubers.csv"); ap.add_argument("--videos", help="補影片ID的檔案(missing_videos.csv 填好 video 欄)"); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--force", action="store_true", help="覆蓋已存在的 songs/<id>.csv（會丟掉你在 CSV 裡的手動修改！）")
a = ap.parse_args()

nm = lambda s: re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or "")).lower()
vts = list(csv.DictReader(open(a.vtubers, encoding="utf-8-sig")))
manual = dict(x.split("=", 1) for x in a.map)
HL = re.compile(r'HYPERLINK\(\s*"([^"]+)"\s*,\s*"([^"]*)"', re.I)
TS = re.compile(r"^\s*(?:(\d+):)?(\d{1,2}):(\d{2})\s*$")
VID = re.compile(r"(?:[?&]v=|youtu\.be/|/live/|/shorts/|/embed/)([\w-]{11})")

def to_vt(sheet):
    if sheet in manual: return manual[sheet]
    k = nm(sheet)
    for r in vts:
        if nm(r["name"]) == k: return r["id"]
    for r in vts:
        n = nm(r["name"])
        if len(k) >= 3 and (k.startswith(n) or n.startswith(k)) and len(n) >= 2: return r["id"]
    return None

def secs(v):
    """各種時間寫法 → 秒；失敗回 None"""
    if v is None or v == "": return None
    if isinstance(v, dt.timedelta): return int(v.total_seconds())
    if isinstance(v, dt.time): return v.hour * 3600 + v.minute * 60 + v.second
    if isinstance(v, dt.datetime): return v.hour * 3600 + v.minute * 60 + v.second
    if isinstance(v, (int, float)): return int(round(v * 86400)) if 0 <= v < 1 else None
    m = TS.match(str(v))
    if m: return int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3])
    return None
hms = lambda s: f"{s//3600}:{s//60%60:02d}:{s%60:02d}"

def to_date(v):
    if isinstance(v, (dt.datetime, dt.date)): return v.strftime("%Y-%m-%d")
    m = re.match(r"\s*(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})", str(v or ""))
    return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}" if m else ""

def row_media(cells, hdr):
    """回傳 (video_id, start_sec, reason)"""
    video = start = None; ts_cells = []
    for i, v in enumerate(cells):
        h = hdr[i] if i < len(hdr) else ""
        if v is None or v == "" or (isinstance(v, str) and "DUMMYFUNCTION" in v): continue
        if isinstance(v, str) and (m := HL.search(v)):
            u = m[1]; mv = VID.search(u)
            if mv and not video:
                video = mv[1]
                t = re.search(r"[?&](?:t|start)=(\d+)", u)
                if t: start = int(t[1])
                elif secs(m[2]) is not None: start = secs(m[2])
            continue
        if h == "video_id" and not video:
            s = str(v).strip(); mv = VID.search(s)
            video = mv[1] if mv else (s if re.fullmatch(r"[\w-]{11}", s) else None)
        elif h in ("timestamp", "備考") and secs(v) is not None: ts_cells.append(secs(v))
    if start is None and ts_cells: start = ts_cells[0]
    if not video: return None, start, "no_video"
    if start is None: return video, None, "no_start"
    return video, start, ""

fill = {}
if a.videos:
    for r in csv.DictReader(open(a.videos, encoding="utf-8-sig")):
        mv = VID.search(r.get("video", "")) or re.fullmatch(r"([\w-]{11})", (r.get("video") or "").strip())
        if mv: fill[(r["vtuber"], r["date"], r["stream_title"])] = mv[1]
missing_all = []
wb = openpyxl.load_workbook(a.xlsx)
out_dir, rep_dir = pathlib.Path(a.out), pathlib.Path(a.report)
COLS = "date,stream_title,title,artist,vtuber,video,start,end,note,verified".split(",")
summary = []; new_vts = {}
for ws in wb:
    vid_id = to_vt(ws.title)
    if not vid_id:
        print(f"!! 分頁「{ws.title}」找不到對應的 vtuber id，請用 --map \"{ws.title}=你想用的id\" 指定（會自動新增到 vtubers.csv）"); summary.append((ws.title, None)); continue
    if not any(r["id"] == vid_id for r in vts): new_vts[vid_id] = ws.title.replace("　", " ")
    hdr = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    idx = {h: i for i, h in enumerate(hdr) if h}
    # 「歌手」後面若有無名欄（例如補充原唱/作曲）當作 note
    extra_i = next((i for i, h in enumerate(hdr) if i > idx["歌手"] and h == "" and i < idx.get("歌唱数", 99)), None)
    good, bad, seen, dup = [], [], set(), 0
    for r in ws.iter_rows(min_row=2, values_only=True):
        r = list(r) + [None] * (len(hdr) - len(r))
        title = (r[idx["曲名"]] or "")
        if str(title).strip() == "": continue
        title = str(title).strip(); artist = str(r[idx["歌手"]] or "").strip()
        stream = str(r[idx["タイトル"]] or "").strip(); date = to_date(r[idx["日付"]])
        note = f"補充:{str(r[extra_i]).strip()}" if extra_i is not None and r[extra_i] else ""
        plain = r[idx["備考"]] if "備考" in idx else None
        if isinstance(plain, str) and not plain.startswith("=") and secs(plain) is None and plain.strip():
            note = (note + " " + plain.strip()).strip()
        video, start, why = row_media(r[idx["日付"] + 1:], hdr[idx["日付"] + 1:])
        base = [date, stream, title, artist, vid_id]
        if why == "no_video" and (vid_id, date, stream) in fill: video, why = fill[(vid_id, date, stream)], ("" if start is not None else "no_start")
        if why == "no_video":
            bad.append(base + ["", why, (note + (f" 時間={hms(start)}" if start is not None else "")).strip()]); continue
        if why:
            bad.append(base + [video or "", why, note]); continue
        if (video, start) in seen: dup += 1; bad.append(base + [video, "dup_start", f"{hms(start)} 與前一首開始時間相同（組曲？重複登錄？） {note}".strip()]); continue
        seen.add((video, start)); good.append(base + [video, hms(start), "", note, ""])
    # 問題列若同一場(標題+日期)的其他列有影片 → 補上推定的影片，方便手動補時間
    known = {(x[0], x[1]): x[5] for x in good}
    for b in bad:
        if not b[5] and (b[0], b[1]) in known: b[5] = known[(b[0], b[1])]; b[7] = (b[7] + " 影片由同場推定").strip(); b[6] = "no_start(影片已推定)"
    summary.append((ws.title, vid_id, len(good), len(bad) - dup, dup, len({x[5] for x in good}), collections.Counter(b[6] for b in bad if b[6] != "dup_start")))
    if not a.dry_run and (out_dir / f"{vid_id}.csv").exists() and not a.force:
        print(f"-- 略過 {vid_id}：{out_dir / (vid_id + '.csv')} 已存在（確定要覆蓋請加 --force；覆蓋會丟掉 CSV 內的手動修改）"); continue
    if not a.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True); rep_dir.mkdir(parents=True, exist_ok=True)
        good.sort(key=lambda x: (x[0], x[5], secs(x[6]) or 0))
        with open(out_dir / f"{vid_id}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f); w.writerow(COLS); w.writerows(good)
        mv = collections.Counter((b[0], b[1]) for b in bad if b[6] == "no_video")
        missing_all += [[vid_id, d, t, n, ""] for (d, t), n in sorted(mv.items())]
        if bad:
            with open(rep_dir / f"{vid_id}_unresolved.csv", "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f); w.writerow(["date", "stream_title", "title", "artist", "vtuber", "video(推定)", "原因", "note"]); w.writerows(bad)

if missing_all and not a.dry_run:
    with open(rep_dir / "missing_videos.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["vtuber", "date", "stream_title", "rows", "video"]); w.writerows(missing_all)
    print(f"\n缺影片ID的直播共 {len(missing_all)} 場 → {rep_dir/'missing_videos.csv'}（填 video 欄後用 --videos 重跑）")
if new_vts and not a.dry_run:
    with open(a.vtubers, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        for i, n in new_vts.items(): w.writerow([i, n, "", "", "", "由 import_xlsx 新增"])
    print("已新增到 vtubers.csv:", new_vts)
print(f"\n{'分頁':<22}{'vtuber id':<18}{'可用':>7}{'缺資料':>7}{'重複':>6}{'影片數':>7}  缺資料原因")
for s in summary:
    if s[1] is None: continue
    print(f"{s[0][:20]:<22}{s[1]:<18}{s[2]:>7}{s[3]:>7}{s[4]:>6}{s[5]:>7}  {dict(s[6])}")
print("\n合計可用:", sum(s[2] for s in summary if s[1]), " 缺資料:", sum(s[3] for s in summary if s[1]))
