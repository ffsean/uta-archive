"""Command-line entry point for the uta-archive Phase 1 backend.

Commands:
  scan         discover channel/playlist videos and save scan metadata
  standardize  standardize an existing raw timeline JSONL file
  publish      append standardized results to the website data directory

The scanner retrieves YouTube comments and description Setlists. Operational
state lives under ./data; public song CSVs remain under ./site/data so GitHub
Pages serves the appended rows without changing the existing frontend.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from backend.publisher import publish as publish_results
from backend.standardizer import build_dictionaries, load_cache, save_cache, standardize
from backend.youtube_scanner import YouTubeScanner, extract_playlist_id, parse_playlist_input


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    file_path = Path(path)
    if not file_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with file_path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{file_path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(value, dict):
                raise ValueError(f"{file_path}:{line_no}: each JSONL line must be an object")
            rows.append(value)
    return rows


def write_jsonl(path: str | Path, rows: Iterable[Mapping[str, Any]], *, append: bool = False) -> int:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if append else "w"
    count = 0
    with file_path.open(mode, encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(dict(row), ensure_ascii=False, sort_keys=True) + "\n")
            count += 1
    return count


def _run_id(record: Mapping[str, Any]) -> str:
    """Stable identity for one raw timeline line across workflow retries."""
    parts = (record.get("video_id", record.get("video", "")), record.get("timestamp", record.get("start", "")), record.get("content", ""))
    payload = "\0".join(str(value or "").strip() for value in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _load_processed_run_ids(path: str | Path) -> set[str]:
    file = Path(path)
    if not file.exists():
        return set()
    value = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"processed run ID file must be a JSON string array: {file}")
    return set(value)


def _save_processed_run_ids(path: str | Path, values: set[str]) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(file.suffix + ".tmp")
    temp.write_text(json.dumps(sorted(values), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(file)


def load_channel_config(path: str | Path) -> list[dict[str, str]]:
    """Accept a JSON array or {channels:[...]}; entries are channel or playlist targets."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"channel config not found: {file_path}")
    value = json.loads(file_path.read_text(encoding="utf-8"))
    if isinstance(value, dict):
        value = value.get("channels")
    if not isinstance(value, list):
        raise ValueError("channels.json must be an array or an object containing a channels array")
    output: list[dict[str, str]] = []
    for index, item in enumerate(value):
        if isinstance(item, str):
            item = {"channel_id": item}
        if not isinstance(item, Mapping):
            raise ValueError(f"channels[{index}] must be a string or object")
        channel_id = str(item.get("channel_id", "")).strip()
        playlist_raw = str(item.get("playlist_id", item.get("playlist", ""))).strip()
        name = str(item.get("name", "")).strip()
        if not channel_id and not playlist_raw:
            raise ValueError(f"channels[{index}] needs channel_id or playlist_id")
        entry = {"channel_id": channel_id, "playlist_id": "", "name": name}
        if playlist_raw:
            playlist_value, _ = parse_playlist_input(playlist_raw)
            entry["playlist_id"] = extract_playlist_id(playlist_value)
        output.append(entry)
    return output


def existing_video_ids(data_dir: str | Path) -> set[str]:
    import csv
    songs_dir = Path(data_dir) / "songs"
    found: set[str] = set()
    if not songs_dir.exists():
        return found
    for csv_path in songs_dir.glob("*.csv"):
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                video = str(row.get("video", "")).strip()
                if video:
                    found.add(video)
    return found


def _google_service_factory(api_key: str):
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError("Google API client missing; install google-api-python-client") from exc
    return build("youtube", "v3", developerKey=api_key, cache_discovery=False)


def _rooted(root: str | Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else Path(root) / path


def command_scan(args: argparse.Namespace) -> int:
    raw_keys = os.environ.get(args.api_key_env, "")
    keys = [part.strip() for part in raw_keys.split(",") if part.strip()]
    if not keys:
        raise RuntimeError(f"environment variable {args.api_key_env} contains no YouTube API keys")
    targets = load_channel_config(_rooted(args.root, args.config))
    client = YouTubeScanner(keys, _google_service_factory)
    processed = existing_video_ids(Path(args.root) / "site" / "data")
    from backend.timeline_scanner import scan_targets
    summary = scan_targets(
        client, targets, processed,
        state_path=_rooted(args.root, args.state),
        output_path=_rooted(args.root, args.output),
        min_timestamps=args.min_timestamps,
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if summary["paused_for_quota"] else 0


def _load_existing_song_rows(data_dir: Path) -> list[dict[str, str]]:
    import csv
    rows: list[dict[str, str]] = []
    songs = data_dir / "songs"
    if songs.exists():
        for path in songs.glob("*.csv"):
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                rows.extend(dict(row) for row in csv.DictReader(handle))
    return rows


def _standardized_to_publish_result(record: Mapping[str, Any]) -> dict[str, Any]:
    source = dict(record)
    output_type = str(source.get("output_type", ""))
    title = str(source.get("standard_song", "")).strip()
    artist = str(source.get("standard_artist", "")).strip()
    ready = output_type == "processed" and bool(title)
    timestamp = source.get("start", source.get("timestamp", ""))
    # The common helper enforces the website's H:MM:SS convention.
    from backend.common import format_start
    try:
        start = format_start(timestamp) if timestamp not in (None, "") else ""
    except (TypeError, ValueError):
        start = ""
    row = {
        "date": source.get("date", source.get("published_jst", "")),
        "stream_title": source.get("stream_title", source.get("video_title", "")),
        "title": title,
        "artist": artist,
        "vtuber": source.get("vtuber", ""),
        "video": source.get("video", source.get("video_id", "")),
        "start": start,
        "end": source.get("end", ""),
        "note": source.get("note", ""),
        "verified": "",
    }
    channel = {
        "channel_id": source.get("channel_id", ""),
        "name": source.get("channel_name", ""),
    }
    return {
        "status": "ready" if ready and start else "pending",
        "row": row,
        "channel": channel,
        "pending": {"raw_content": source.get("content", ""), "source": source, "reason": "standardization_or_timestamp_needs_review"},
        "run_id": source.get("run_id", ""),
    }


def command_standardize(args: argparse.Namespace) -> int:
    data_dir = Path(args.root) / "data"
    site_data_dir = Path(args.root) / "site" / "data"
    input_path = _rooted(args.root, args.input)
    output_path = _rooted(args.root, args.output)
    records = read_jsonl(input_path)
    for record in records:
        record.setdefault("run_id", _run_id(record))
    processed_path = data_dir / "cache" / "processed_run_ids.json"
    processed_ids = _load_processed_run_ids(processed_path)
    existing = _load_existing_song_rows(site_data_dir)
    canonical, artists = build_dictionaries(existing)
    from backend.alias_store import build_alias_map
    alias_map = build_alias_map(data_dir)
    cache_path = data_dir / "cache" / "standardizer-cache.json"
    cache = load_cache(cache_path)
    results = standardize(records, args.mode, canonical_map=canonical, alias_map=alias_map, artist_by_song=artists, cache=cache, processed_run_ids=processed_ids)
    # Persist only the standardizer's cache; the input raw content remains in JSONL.
    updated_cache = dict(cache)
    for item in results:
        content = str(item.get("content", ""))
        if content:
            updated_cache[content] = {k: item.get(k) for k in ("song_name", "artist_name", "standard_song", "standard_artist", "method", "confidence", "output_type")}
    save_cache(updated_cache, cache_path)
    publish_items = [_standardized_to_publish_result(item) for item in results]
    count = write_jsonl(output_path, publish_items)
    print(json.dumps({"input_records": len(records), "standardized": len(results), "output_records": count, "mode": args.mode, "output": str(output_path)}, ensure_ascii=False))
    return 0


def command_publish(args: argparse.Namespace) -> int:
    root = Path(args.root)
    items = read_jsonl(_rooted(args.root, args.input))
    summary = publish_results(items, data_dir=root / "site" / "data", pending_dir=root / "data" / "pending")
    # Mark rows processed only after publisher has completed. If publish raises,
    # the checkpoint is untouched and the next Actions run safely retries them.
    processed_path = root / "data" / "cache" / "processed_run_ids.json"
    processed = _load_processed_run_ids(processed_path)
    processed.update(str(item.get("run_id")) for item in items if item.get("run_id"))
    _save_processed_run_ids(processed_path, processed)
    print(json.dumps(summary, ensure_ascii=False))
    return 0



def command_validate(args: argparse.Namespace) -> int:
    from backend.data_validator import validate_all
    result = validate_all(Path(args.root) / "site" / "data")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="uta-archive", description="uta-archive Phase 1 backend")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan configured YouTube channels/playlists")
    scan.add_argument("--root", default=".", help="repository root")
    scan.add_argument("--config", default="data/config/channels.json")
    scan.add_argument("--output", default="data/pending/raw-timeline.jsonl")
    scan.add_argument("--api-key-env", default="YOUTUBE_API")
    scan.add_argument("--state", default="data/cache/scan-state.json", help="persistent per-video scan checkpoint")
    scan.add_argument("--min-timestamps", type=int, default=3, help="minimum timestamps per comment (legacy default: 3)")
    scan.set_defaults(func=command_scan)

    std = sub.add_parser("standardize", help="standardize raw timeline JSONL records")
    std.add_argument("--root", default=".")
    std.add_argument("--input", default="data/pending/raw-timeline.jsonl")
    std.add_argument("--output", default="data/pending/standardized-results.jsonl")
    std.add_argument("--mode", choices=("incremental", "review"), default="incremental")
    std.set_defaults(func=command_standardize)

    pub = sub.add_parser("publish", help="append ready rows and route uncertain rows to pending")
    pub.add_argument("--root", default=".")
    pub.add_argument("--input", default="data/pending/standardized-results.jsonl")
    pub.set_defaults(func=command_publish)

    validate = sub.add_parser("validate", help="validate website CSV schemas and references")
    validate.add_argument("--root", default=".")
    validate.set_defaults(func=command_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
