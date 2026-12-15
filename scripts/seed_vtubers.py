#!/usr/bin/env python3
"""從 utayose 的 zip 解壓目錄產生 data/vtubers.csv 種子（只取 id/名稱/讀音/頻道ID/顏色）。
用法: python3 scripts/seed_vtubers.py <解壓後的 utayose.vercel.app/data 目錄>
已存在的 vtubers.csv 不會被覆蓋其手動欄位（以 id 合併，保留你的 note/reading）。"""
import csv, json, sys, pathlib
src = pathlib.Path(sys.argv[1])
out = pathlib.Path(__file__).resolve().parent.parent / "data" / "vtubers.csv"
manifest = json.load(open(src / "manifest.json", encoding="utf-8"))
readings = json.load(open(src / "singer-readings.json", encoding="utf-8"))
cols = ["id", "name", "reading", "channel_id", "color", "note"]
old = {}
if out.exists():
    old = {r["id"]: r for r in csv.DictReader(open(out, encoding="utf-8-sig"))}
rows = {}
for m in manifest:
    r = old.get(m["id"], {})
    rows[m["id"]] = {
        "id": m["id"], "name": m["name"],
        "reading": r.get("reading") or readings.get(m["name"], ""),
        "channel_id": m.get("channelId", ""),
        "color": m.get("imageColor") or m.get("color", ""),
        "note": r.get("note", ""),
    }
for k, r in old.items():          # 你自己新增的不會被丟掉
    rows.setdefault(k, r)
with open(out, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
    for r in sorted(rows.values(), key=lambda r: r.get("reading") or r["name"]):
        w.writerow({c: r.get(c, "") for c in cols})
print(f"wrote {len(rows)} vtubers -> {out}")
