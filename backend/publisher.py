"""Publish standardized records into the existing uta-archive CSV layout.

Input contract for each result:
    {
      "status": "ready" | "pending",  # defaults to ready
      "row": {<existing song CSV columns>},
      "channel": {"channel_id": "UC...", "name": "Channel name"},
      "pending": {...}  # optional raw/source context retained for review
    }

`data_dir` points to the site's data/ directory (the directory containing
vtubers.csv, index.json, and songs/). The module never rewrites existing song
rows; it appends new rows with the site's column order and CRLF line endings.
"""
from __future__ import annotations

import csv
import json
import re
import hashlib
from pathlib import Path
from typing import Iterable, Mapping, Any

SONG_COLUMNS = ["date", "stream_title", "title", "artist", "vtuber", "video", "start", "end", "note", "verified"]
VTUBER_COLUMNS = ["id", "name", "reading", "channel_id", "color", "note"]


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _append_csv(path: Path, columns: list[str], rows: list[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    needs_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore", lineterminator="\r\n")
        if needs_header:
            writer.writeheader()
        for row in rows:
            writer.writerow({key: "" if row.get(key) is None else row.get(key, "") for key in columns})


def _slug(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "channel-" + hashlib.sha1(value.encode("utf-8")).hexdigest()[:8]


def _pending_write(pending_dir: Path, item: Mapping[str, Any]) -> None:
    pending_dir.mkdir(parents=True, exist_ok=True)
    path = pending_dir / "publish-pending.jsonl"
    serialized = json.dumps(dict(item), ensure_ascii=False, sort_keys=True)
    if path.exists():
        with path.open("r", encoding="utf-8") as existing:
            if any(line.rstrip("\r\n") == serialized for line in existing):
                return
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(serialized + "\n")


def publish(results: Iterable[Mapping[str, Any]], *, data_dir: str | Path, pending_dir: str | Path | None = None) -> dict[str, int]:
    """Append ready songs and route uncertain/invalid records to pending.

    A video already present in any song CSV is skipped as a whole, matching
    the migration plan. Duplicate keys within this batch are also skipped;
    distinct songs from a new video remain eligible.
    """
    root = Path(data_dir)
    songs_dir = root / "songs"
    vtubers_path = root / "vtubers.csv"
    index_path = root / "index.json"
    pending_dir = Path(pending_dir) if pending_dir is not None else root / "pending"

    vtubers = _read_csv(vtubers_path)
    by_channel = {r.get("channel_id", "").strip(): r for r in vtubers if r.get("channel_id", "").strip()}
    used_ids = {r.get("id", "").strip() for r in vtubers}

    # Build the published-video and exact-key indexes from existing song CSVs.
    published_videos: set[str] = set()
    published_keys: set[tuple[str, str, str]] = set()
    if songs_dir.exists():
        for csv_path in songs_dir.glob("*.csv"):
            for old in _read_csv(csv_path):
                video = old.get("video", "").strip()
                if video:
                    published_videos.add(video)
                    published_keys.add((video, old.get("start", "").strip(), old.get("title", "").strip()))

    if index_path.exists():
        try:
            index_items = json.loads(index_path.read_text(encoding="utf-8"))
            if not isinstance(index_items, list):
                raise ValueError("index.json must contain a JSON array")
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(f"Invalid index.json: {exc}") from exc
    else:
        index_items = []

    queued: dict[str, list[dict[str, Any]]] = {}
    batch_keys: set[tuple[str, str, str]] = set()
    pending_count = skipped_count = added_channels = 0

    for result in results:
        if not isinstance(result, Mapping):
            raise TypeError("each publish result must be a mapping")
        status = str(result.get("status", "ready")).lower()
        row = result.get("row")
        if status != "ready" or not isinstance(row, Mapping):
            _pending_write(pending_dir, result)
            pending_count += 1
            continue

        song = {k: "" if row.get(k) is None else str(row.get(k, "")) for k in SONG_COLUMNS}
        video, start, title = song["video"].strip(), song["start"].strip(), song["title"].strip()
        if not video or not start or not title:
            _pending_write(pending_dir, {"reason": "missing_duplicate_key_field", "result": dict(result)})
            pending_count += 1
            continue
        key = (video, start, title)
        if video in published_videos or key in published_keys or key in batch_keys:
            skipped_count += 1
            continue

        channel_id = str(result.get("channel", {}).get("channel_id", "")).strip() if isinstance(result.get("channel"), Mapping) else ""
        if not channel_id:
            # Existing vtuber id may already be provided in the row.
            vtuber_id = song["vtuber"].strip()
            if not vtuber_id or vtuber_id not in used_ids:
                _pending_write(pending_dir, {"reason": "channel_mapping_missing", "result": dict(result)})
                pending_count += 1
                continue
        else:
            channel = by_channel.get(channel_id)
            if channel is None:
                channel_info = result.get("channel", {})
                channel_name = str(channel_info.get("name", "")).strip()
                if not channel_name:
                    _pending_write(pending_dir, {"reason": "unknown_channel_name_missing", "result": dict(result)})
                    pending_count += 1
                    continue
                base_id = _slug(channel_name)
                vtuber_id = base_id
                suffix = 2
                while vtuber_id in used_ids:
                    vtuber_id = f"{base_id}-{suffix}"
                    suffix += 1
                new_vtuber = {"id": vtuber_id, "name": channel_name, "reading": "", "channel_id": channel_id, "color": "", "note": ""}
                vtubers.append(new_vtuber)
                by_channel[channel_id] = new_vtuber
                used_ids.add(vtuber_id)
                added_channels += 1
            else:
                vtuber_id = channel["id"]
        song["vtuber"] = vtuber_id
        queued.setdefault(vtuber_id, []).append(song)
        batch_keys.add(key)

    # Commit metadata and song rows only after input processing has completed.
    if added_channels:
        _append_csv(vtubers_path, VTUBER_COLUMNS, vtubers[-added_channels:])
    for vtuber_id, rows in queued.items():
        target = songs_dir / f"{vtuber_id}.csv"
        _append_csv(target, SONG_COLUMNS, rows)
        rel = f"songs/{vtuber_id}.csv"
        if rel not in index_items:
            index_items.append(rel)
    if queued:
        songs_dir.mkdir(parents=True, exist_ok=True)
        index_path.parent.mkdir(parents=True, exist_ok=True)
        index_path.write_text(json.dumps(index_items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "published": sum(len(rows) for rows in queued.values()),
        "pending": pending_count,
        "skipped_duplicates": skipped_count,
        "new_channels": added_channels,
    }
