"""取得 YouTube 留言時間軸與影片描述 Setlist。

邏輯依 uta-archive-handoff/notebook_cells/cell00_timeline_scanner.py 移植；
所有 API 呼叫透過注入的 YouTubeScanner，避免 import 時連線。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from backend.timeline_parser import parse_comment, parse_description
from backend.youtube_scanner import is_valid_singing_title


def _jst_date(value: str) -> str:
    """UTC RFC3339 -> YYYY-MM-DD in JST; malformed input stays blank."""
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        from datetime import timedelta
        return (dt.astimezone(timezone.utc) + timedelta(hours=9)).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return ""


def _api_error_reason(exc: Exception) -> tuple[int | None, str]:
    status = getattr(getattr(exc, "resp", None), "status", None)
    reason = ""
    details = getattr(exc, "error_details", None) or []
    if details and isinstance(details[0], Mapping):
        reason = str(details[0].get("reason", ""))
    return status, reason


def _execute_api(client, resource_name: str, method_name: str, **kwargs):
    """Build each request from the current service so key rotation uses the new key."""
    while client.service is not None:
        resource = getattr(client.service, resource_name)()
        request = getattr(resource, method_name)(**kwargs)
        try:
            return request.execute()
        except Exception as exc:
            if "quotaExceeded" not in str(exc):
                raise
            if not client.rotate_key():
                return None
    return None


def fetch_comments(client, video_id: str, *, min_timestamps: int = 3) -> tuple[list[dict[str, str]], bool, str]:
    """Fetch every comment page; bool indicates whether pagination completed."""
    results: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    token = None
    while client.service is not None:
        try:
            response = _execute_api(
                client, "commentThreads", "list",
                part="snippet", videoId=video_id, maxResults=100,
                pageToken=token, textFormat="plainText",
            )
        except Exception as exc:
            status, reason = _api_error_reason(exc)
            if status == 403 and reason in {"commentsDisabled", "forbidden"}:
                return [], True, "comments_disabled" if reason == "commentsDisabled" else "comments_forbidden"
            if status == 404:
                return [], True, "deleted_video"
            raise
        if response is None:
            return results, client.service is not None, "api_unavailable"
        for item in response.get("items", []):
            top = (((item.get("snippet") or {}).get("topLevelComment") or {}).get("snippet") or {})
            text = str(top.get("textDisplay", ""))
            username = str(top.get("authorDisplayName", ""))
            for row in parse_comment(text, username, min_timestamps=min_timestamps):
                key = (row["timestamp"], row["content"])
                if key in seen:
                    continue
                seen.add(key)
                results.append(row)
        token = response.get("nextPageToken")
        if not token:
            return results, True, "comments"
    return results, False, "quota_exhausted"


def fetch_description_setlist(client, video_id: str) -> tuple[list[dict[str, str]], bool]:
    """Fetch video description and parse its Setlist fallback."""
    if client.service is None:
        return [], False
    response = _execute_api(client, "videos", "list", part="snippet", id=video_id)
    if response is None:
        return [], client.service is not None
    items = response.get("items", [])
    if not items:
        return [], True
    description = str((items[0].get("snippet") or {}).get("description", ""))
    return parse_description(description), True


def load_scan_state(path: str | Path) -> dict[str, Any]:
    file = Path(path)
    if not file.exists():
        return {"completed_videos": {}, "completed_targets": {}}
    value = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("scan state must be a JSON object")
    value.setdefault("completed_videos", {})
    value.setdefault("completed_targets", {})
    return value


def save_scan_state(path: str | Path, state: Mapping[str, Any]) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(file.suffix + ".tmp")
    temp.write_text(json.dumps(dict(state), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(file)


def scan_targets(client, targets: list[dict[str, str]], processed_video_ids: set[str], *,
                 state_path: str | Path, output_path: str | Path,
                 min_timestamps: int = 3) -> dict[str, Any]:
    """Scan configured channels/playlists, checkpoint completed videos, append raw JSONL.

    Existing website CSV videos are safe-stop boundaries. A video is checkpointed only
    after comment pagination and (when needed) description fallback have completed.
    Partial comment pages are discarded on quota exhaustion and retried next run.
    """
    state = load_scan_state(state_path)
    done = state["completed_videos"]
    records: list[dict[str, Any]] = []
    discovered_count = 0
    completed_count = 0
    paused = False
    today = datetime.now(timezone.utc).date().isoformat()

    for target in targets:
        channel_id = str(target.get("channel_id", ""))
        channel_name = str(target.get("name", ""))
        playlist_id = str(target.get("playlist_id", ""))
        scan_id = playlist_id or channel_id
        if not scan_id:
            continue
        # Completed videos with no songs also form a safe-stop boundary on later runs.
        known_processed = set(processed_video_ids) | set(done)
        videos = (client.scan_playlist(playlist_id, known_processed)
                  if playlist_id else client.scan_channel(channel_id, known_processed))
        for video in videos:
            video_id = video["video_id"]
            if video_id in processed_video_ids or video_id in done:
                continue
            discovered_count += 1
            title = str(video.get("video_title", ""))
            if not playlist_id and not is_valid_singing_title(title):
                done[video_id] = {"status": "skipped_non_singing_title", "completed_at": datetime.now(timezone.utc).isoformat()}
                completed_count += 1
                save_scan_state(state_path, state)
                continue

            comments, comments_complete, source = fetch_comments(client, video_id, min_timestamps=min_timestamps)
            if not comments_complete or client.service is None:
                paused = True
                break
            rows = comments
            if not rows:
                rows, description_complete = fetch_description_setlist(client, video_id)
                if not description_complete or client.service is None:
                    paused = True
                    break
                source = "description_setlist"

            published = str(video.get("published_at", ""))
            video_channel_id = str(video.get("channel_id") or channel_id)
            video_channel_name = str(video.get("channel_name") or channel_name)
            common = {
                "channel_id": video_channel_id,
                "channel_name": video_channel_name,
                "video_id": video_id,
                "video_title": title,
                "published_jst": _jst_date(published),
                "published_at": published,
                "scan_type": "playlist" if playlist_id else "channel",
                "scan_id": scan_id,
                "data_source": source,
                "scanned_at": datetime.now(timezone.utc).isoformat(),
            }
            for row in rows:
                records.append({**common, **row})
            done[video_id] = {
                "status": "completed_with_records" if rows else "completed_no_timeline",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "record_count": len(rows),
            }
            completed_count += 1
            save_scan_state(state_path, state)
        if paused:
            break
        state["completed_targets"][scan_id] = today
        save_scan_state(state_path, state)

    # JSONL append is de-duplicated by video/start/content to make reruns safe.
    out = Path(output_path)
    existing: set[tuple[str, str, str]] = set()
    if out.exists():
        with out.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    old = json.loads(line)
                    existing.add((str(old.get("video_id", "")), str(old.get("timestamp", "")), str(old.get("content", ""))))
                except json.JSONDecodeError:
                    continue
    added = 0
    if records:
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a", encoding="utf-8", newline="\n") as handle:
            for row in records:
                key = (str(row.get("video_id", "")), str(row.get("timestamp", "")), str(row.get("content", "")))
                if key in existing:
                    continue
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
                existing.add(key)
                added += 1

    return {
        "targets": len(targets), "discovered_videos": discovered_count,
        "completed_videos": completed_count, "raw_records_added": added,
        "paused_for_quota": paused or client.service is None,
        "state": str(state_path), "output": str(out),
    }
