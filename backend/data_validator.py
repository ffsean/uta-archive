"""Read-only validation of uta-archive's existing website data files."""
from __future__ import annotations

import csv
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

VTUBER_COLUMNS = ["id", "name", "reading", "channel_id", "color", "note"]
SONG_COLUMNS = ["date", "stream_title", "title", "artist", "vtuber", "video", "start", "end", "note", "verified"]
COVER_COLUMNS = ["date", "title", "artist", "vtuber", "video", "start", "end", "note", "verified"]
START_RE = re.compile(r"^\d+:([0-5]\d):([0-5]\d)$")
VIDEO_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _issue(level: str, code: str, path: Path | str, message: str, row: int | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"level": level, "code": code, "path": str(path), "message": message}
    if row is not None:
        item["row"] = row
    return item


def _read_csv(path: Path, expected: list[str], issues: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not path.exists():
        issues.append(_issue("error", "missing_file", path, "檔案不存在"))
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != expected:
                issues.append(_issue("error", "header_mismatch", path,
                                     f"欄位應為 {expected}，實際為 {reader.fieldnames}"))
                return []
            rows = []
            for row in reader:
                if None in row:
                    issues.append(_issue("error", "extra_columns", path, "資料列欄位數多於表頭", reader.line_num))
                rows.append({key: (value or "") for key, value in row.items() if key is not None})
            return rows
    except (OSError, UnicodeError, csv.Error) as exc:
        issues.append(_issue("error", "csv_read_error", path, str(exc)))
        return []


def validate_all(data_dir: str | Path) -> dict[str, Any]:
    """Validate all website CSVs and index.json without modifying any file.

    Returns {ok, files_checked, rows_checked, errors, warnings, issues}.
    Existing empty optional fields (artist/end/verified) are allowed.
    """
    root = Path(data_dir)
    issues: list[dict[str, Any]] = []
    files_checked = 0
    rows_checked = 0

    vtubers_path = root / "vtubers.csv"
    vtubers = _read_csv(vtubers_path, VTUBER_COLUMNS, issues)
    files_checked += int(vtubers_path.exists())
    rows_checked += len(vtubers)
    ids: set[str] = set()
    channel_ids: set[str] = set()
    for number, row in enumerate(vtubers, 2):
        ident = row["id"].strip()
        if not ident:
            issues.append(_issue("error", "empty_vtuber_id", vtubers_path, "vtuber id 不可空白", number))
        elif ident in ids:
            issues.append(_issue("error", "duplicate_vtuber_id", vtubers_path, f"重複 id：{ident}", number))
        ids.add(ident)
        channel = row["channel_id"].strip()
        if channel:
            if channel in channel_ids:
                issues.append(_issue("warning", "duplicate_channel_id", vtubers_path, f"channel_id 重複：{channel}", number))
            channel_ids.add(channel)

    index_path = root / "index.json"
    index_entries: list[str] = []
    if not index_path.exists():
        issues.append(_issue("error", "missing_file", index_path, "檔案不存在"))
    else:
        files_checked += 1
        try:
            value = json.loads(index_path.read_text(encoding="utf-8"))
            if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                issues.append(_issue("error", "invalid_index", index_path, "index.json 必須是字串陣列"))
            else:
                index_entries = value
                if len(index_entries) != len(set(index_entries)):
                    issues.append(_issue("error", "duplicate_index_entry", index_path, "index.json 有重複路徑"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            issues.append(_issue("error", "invalid_index", index_path, str(exc)))

    listed = set(index_entries)
    for entry in index_entries:
        rel = Path(entry)
        if rel.is_absolute() or ".." in rel.parts:
            issues.append(_issue("error", "unsafe_index_path", index_path, f"不允許的路徑：{entry}"))
            continue
        target = root / rel
        if not target.is_file():
            issues.append(_issue("error", "index_file_missing", index_path, f"索引檔案不存在：{entry}"))

    song_paths = sorted((root / "songs").glob("*.csv")) if (root / "songs").exists() else []
    expected_song_entries = {f"songs/{p.name}" for p in song_paths}
    for missing in sorted(expected_song_entries - listed):
        issues.append(_issue("error", "song_file_not_indexed", index_path, f"歌曲檔未列入 index.json：{missing}"))
    for extra in sorted(x for x in listed if x.startswith("songs/") and x not in expected_song_entries):
        # Already reported missing file above; this adds no duplicate issue.
        pass

    for path in song_paths:
        rows = _read_csv(path, SONG_COLUMNS, issues)
        files_checked += 1
        rows_checked += len(rows)
        for number, row in enumerate(rows, 2):
            if row["date"].strip():
                try:
                    date.fromisoformat(row["date"].strip())
                except ValueError:
                    issues.append(_issue("error", "invalid_date", path, f"日期不是 YYYY-MM-DD：{row['date']}", number))
            else:
                issues.append(_issue("error", "empty_date", path, "date 不可空白", number))
            for field in ("title", "stream_title", "video", "start", "vtuber"):
                if not row[field].strip():
                    issues.append(_issue("error", f"empty_{field}", path, f"{field} 不可空白", number))
            if row["start"].strip() and not START_RE.fullmatch(row["start"].strip()):
                issues.append(_issue("error", "invalid_start", path, f"start 格式應為 H:MM:SS：{row['start']}", number))
            if row["end"].strip() and not START_RE.fullmatch(row["end"].strip()):
                issues.append(_issue("error", "invalid_end", path, f"end 格式應為 H:MM:SS：{row['end']}", number))
            if row["video"].strip() and not VIDEO_RE.fullmatch(row["video"].strip()):
                issues.append(_issue("warning", "unusual_video_id", path, f"video ID 長度或字元不常見：{row['video']}", number))
            if row["vtuber"].strip() and row["vtuber"].strip() not in ids:
                issues.append(_issue("error", "unknown_vtuber", path, f"vtuber id 不存在於 vtubers.csv：{row['vtuber']}", number))

    for filename, expected in (("songs.csv", SONG_COLUMNS), ("covers.csv", COVER_COLUMNS)):
        path = root / filename
        rows = _read_csv(path, expected, issues)
        files_checked += int(path.exists())
        rows_checked += len(rows)

    errors = sum(item["level"] == "error" for item in issues)
    warnings = sum(item["level"] == "warning" for item in issues)
    return {"ok": errors == 0, "files_checked": files_checked, "rows_checked": rows_checked,
            "errors": errors, "warnings": warnings, "issues": issues}
