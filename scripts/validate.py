#!/usr/bin/env python3
"""檢查 data/songs.csv、covers.csv、vtubers.csv。有錯誤 exit 1（GitHub Actions 會擋住不部署）。
用法: python3 scripts/validate.py [--strict]   (--strict：警告也算錯，例如未校對、缺結束時間)"""
import csv, re, sys, pathlib, collections
from urllib.parse import urlparse, parse_qs
D = pathlib.Path(__file__).resolve().parent.parent / "data"
strict = "--strict" in sys.argv
errs, warns = [], []
warns_by = collections.defaultdict(list)

import json
def rd(name, optional=False):
    p = D / name
    if not p.exists():
        if optional: return []
        errs.append(f"找不到 data/{name}"); return []
    return [{k: (v or "") for k, v in r.items() if k} for r in csv.DictReader(open(p, encoding="utf-8-sig", newline=""))]

def tsec(s):
    s = s.strip()
    if not s: return None
    if s.isdigit(): return int(s)
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{1,2})", s)
    if m: return int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3])
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", s, re.I)
    if m and any(m.groups()): return int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0)
    return False
bad = lambda x: x is False
def vid(v):
    v = v.strip()
    if re.fullmatch(r"[\w-]{11}", v): return v, None
    u = urlparse(v); q = parse_qs(u.query); i = q.get("v", [None])[0]
    if not i:
        m = re.match(r"/(?:live|shorts|embed)/([\w-]{11})", u.path)
        i = m[1] if m else (u.path[1:12] if u.hostname == "youtu.be" else None)
    t = (q.get("t") or q.get("start") or [None])[0]
    return (i if i and re.fullmatch(r"[\w-]{11}", i) else None), t

vts = rd("vtubers.csv"); ids = collections.Counter(v.get("id", "") for v in vts)
for k, n in ids.items():
    if n > 1 or not k: errs.append(f"vtubers.csv: id 空白或重複 '{k}' x{n}")

def check(names, kind):
    seen = {}; per = collections.defaultdict(list); allrows = []
    for name in names:
        rows = rd(name, optional=(kind == "cover")); allrows += rows; _check_rows(name, rows, kind, seen, per)
    if kind == "live":   # 每支影片最後一首沒有 end → 網站只會播 5 分鐘
        nolast = sum(1 for v, lst in per.items() if not max(lst)[1])
        if nolast: warns.append(f"{nolast} 場歌枠的最後一首沒填 end（網站會預設只播 5 分鐘）")
    return allrows, per

def _check_rows(name, rows, kind, seen, per):
    required = ("date", "title", "vtuber", "video")
    for n, r in enumerate(rows, start=2):
        w = f"{name}:{n}"
        for c in required:
            if not r.get(c, "").strip(): errs.append(f"{w} 缺少 {c}")
        for c in ("artist",) + (("stream_title",) if kind == "live" else ()):
            if not r.get(c, "").strip(): warns_by[c].append(w)
        if r.get("date") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["date"]): errs.append(f"{w} 日期需為 YYYY-MM-DD：{r['date']}")
        if r.get("vtuber") and r["vtuber"] not in ids: errs.append(f"{w} vtuber id 不在 vtubers.csv：{r['vtuber']}")
        v, t = vid(r.get("video", "")) if r.get("video") else (None, None)
        if r.get("video") and not v: errs.append(f"{w} 影片連結/ID 無法辨識：{r['video']}")
        s, e = tsec(r.get("start", "")), tsec(r.get("end", ""))
        if bad(s): errs.append(f"{w} start 格式錯誤：{r['start']}")
        if bad(e): errs.append(f"{w} end 格式錯誤：{r['end']}")
        if kind == "live" and s is None and not t: warns.append(f"{w} 沒有開始時間（從 0:00 播放）")
        if None not in (s, e) and not bad(s) and not bad(e) and e <= s: errs.append(f"{w} end 必須晚於 start")
        start = s if (s is not None and not bad(s)) else (tsec(t or "") or 0)
        if v:
            key = (v, start)
            if key in seen: errs.append(f"{w} 與第 {seen[key]} 行重複（同影片同開始時間）")
            seen[key] = f"{name}:{n}"; per[v].append((start, e, n))
        if "SAMPLE" in (r.get("stream_title", "") + r.get("note", "") + r.get("title", "")): warns.append(f"{w} 仍是範例資料")
        if strict and not r.get("verified", "").strip(): warns_by["verified"].append(w)

files = sorted(p.relative_to(D).as_posix() for p in D.glob("songs/*.csv"))
if (D / "songs.csv").exists(): files.append("songs.csv")
songs, per = check(files, "live"); covers, _ = check(["covers.csv"], "cover")
for c, lst in warns_by.items():
    if lst: warns.append(f"{len(lst)} 列沒填 {c}（例：{', '.join(lst[:3])}）")
if not errs: json.dump(files, open(D / "index.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
used = {r["vtuber"] for r in songs + covers}
print(f"檔案: {len(files)}  vtubers: {len(vts)}（有資料 {len(used & set(ids))}）  songs: {len(songs)}  歌枠影片: {len(per)}  covers: {len(covers)}  已校對: {sum(1 for r in songs+covers if r['verified'].strip())}")
for w in warns[:40]: print("WARN ", w)
if len(warns) > 40: print(f"WARN  …另有 {len(warns)-40} 則警告")
if errs: print(f"共 {len(errs)} 個錯誤（只列前 60 個）")
errs[:] = errs[:60] + ([] if len(errs) <= 60 else [])
for e in errs: print("ERROR", e)
sys.exit(1 if errs or (strict and warns) else 0)
