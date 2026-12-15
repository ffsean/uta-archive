"""Duplicate detection for Uta Archive website song rows.

Published CSV policy:
- If a video ID is already present in the published CSV set, skip that video.
- Otherwise, use (video, start, title) as the exact duplicate key.

Within one incoming batch, only repeated exact keys are removed. Different songs
from the same not-yet-published video remain eligible for publication.
"""

from collections.abc import Iterable, Mapping


def _text(value):
    """Return a stripped string, or an empty string for non-string values."""
    return value.strip() if isinstance(value, str) else ""


def duplicate_key(row):
    """Build the plan-defined key (video, start, title); return None if incomplete."""
    if not isinstance(row, Mapping):
        raise TypeError("row must be a mapping")
    video = _text(row.get("video"))
    start = _text(row.get("start"))
    title = _text(row.get("title"))
    if not video or not start or not title:
        return None
    return video, start, title


def _materialize_rows(rows, name):
    if rows is None:
        return []
    if isinstance(rows, (str, bytes, Mapping)) or not isinstance(rows, Iterable):
        raise TypeError(f"{name} must be an iterable of row mappings")
    result = list(rows)
    if any(not isinstance(row, Mapping) for row in result):
        raise TypeError(f"every item in {name} must be a mapping")
    return result


def build_existing_index(existing_rows=()):
    """Return (published_video_ids, published_duplicate_keys) from CSV rows."""
    rows = _materialize_rows(existing_rows, "existing_rows")
    videos = set()
    keys = set()
    for row in rows:
        video = _text(row.get("video"))
        if video:
            videos.add(video)
        key = duplicate_key(row)
        if key is not None:
            keys.add(key)
    return videos, keys


def is_duplicate(row, existing_rows=(), *, existing_videos=None, existing_keys=None):
    """Check whether a candidate conflicts with already-published CSV data.

    `existing_rows` is the simplest interface and derives both indexes. Callers
    that already maintain indexes may pass `existing_videos` and/or
    `existing_keys` to avoid rebuilding them. A published video is always
    considered duplicate, even if its new timestamp/title differs.
    """
    key = duplicate_key(row)
    if key is None:
        return False

    if existing_videos is None or existing_keys is None:
        derived_videos, derived_keys = build_existing_index(existing_rows)
        if existing_videos is None:
            existing_videos = derived_videos
        if existing_keys is None:
            existing_keys = derived_keys

    video = key[0]
    return video in existing_videos or key in existing_keys


def deduplicate_rows(rows, existing_rows=()):
    """Filter published videos and repeated exact keys from an incoming batch.

    Keeps original row objects and input order. It deliberately does not mark a
    newly accepted video as published while iterating, so multiple distinct
    songs from the same new video are retained.
    """
    incoming = _materialize_rows(rows, "rows")
    published_videos, published_keys = build_existing_index(existing_rows)
    seen_batch_keys = set()
    accepted = []

    for row in incoming:
        key = duplicate_key(row)
        if key is None:
            # Incomplete rows cannot be safely deduplicated; leave validation to
            # data_validator.py rather than silently dropping source material.
            accepted.append(row)
            continue
        if key[0] in published_videos or key in published_keys or key in seen_batch_keys:
            continue
        accepted.append(row)
        seen_batch_keys.add(key)

    return accepted
