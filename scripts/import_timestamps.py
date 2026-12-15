#!/usr/bin/env python3
"""把 YouTube 說明欄/留言的歌單時間軸一次轉成 songs.csv 的列（verified 留空，等你校對）。
用法:
  python3 scripts/import_timestamps.py --video https://youtu.be/XXXXXXXXXXX --vtuber bonchan \\
      --date 2026-01-01 --title "【歌枠】xxx" < timestamps.txt
  # 或直接貼上後按 Ctrl-D（Windows: Ctrl-Z Enter）
每行格式例：  1:23:45 曲名 / 原唱   ｜  01. 5:30 曲名 - 原唱   ｜  [0:03:10] 曲名／原唱
  --artist-first   該場是「原唱 - 曲名」的寫法
  --dry-run        只預覽，不寫檔
沒有原唱的行 artist 會是空白，validate.py 會提醒你補。"""
import argparse, csv, re, sys, pathlib
ap = argparse.ArgumentParser()
ap.add_argument("--video", required=True); ap.add_argument("--vtuber", required=True)
ap.add_argument("--date", required=True); ap.add_argument("--title", required=True)
ap.add_argument("--artist-first", action="store_true"); ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--end", help="最後一首的結束時間（選填）")
a = ap.parse_args()
LINE = re.compile(r"^\s*(?:\d{1,3}[.)、]\s*)?[\[(【]?((?:\d+:)?\d{1,2}:\d{2})[\])】]?\s*[-–—~〜:：]?\s*(.+?)\s*$")
SEP = re.compile(r"\s*(?:／|\s/\s|\s[-–—]\s|\sby\s)\s*", re.I)
rows = []
for ln in sys.stdin.read().splitlines():
    m = LINE.match(ln)
    if not m: continue
    ts, rest = m[1], m[2]
    parts = SEP.split(rest, maxsplit=1)
    title, artist = (parts + [""])[:2]
    if a.artist_first: title, artist = artist, title
    rows.append([ts, title.strip(), artist.strip()])
if not rows: sys.exit("沒有解析到任何『時間 曲名』的行")
f = pathlib.Path(__file__).resolve().parent.parent / "data" / "songs.csv"
cols = next(csv.reader(open(f, encoding="utf-8-sig")))
out = []
for i, (ts, title, artist) in enumerate(rows):
    r = dict(date=a.date, stream_title=a.title, title=title, artist=artist, vtuber=a.vtuber, video=a.video, start=ts, end=(a.end if i == len(rows) - 1 and a.end else ""), note="", verified="")
    out.append([r.get(c, "") for c in cols])
    print(f"{ts:>8}  {title}  /  {artist or '(缺原唱)'}")
if a.dry_run: sys.exit(0)
needs_nl = f.read_bytes()[-1:] not in (b"\n", b"")
with open(f, "a", encoding="utf-8", newline="") as fh:
    if needs_nl: fh.write("\n")
    csv.writer(fh).writerows(out)
print(f"\n已追加 {len(out)} 列到 {f}；請跑 validate.py，並對照影片校對後把 verified 填 y")
