"""Shared CSV, path, and timestamp helpers for uta-archive backend."""
from __future__ import annotations

import csv
from datetime import timedelta
from pathlib import Path
from typing import Iterable, Mapping, Sequence

SONG_FIELDS: tuple[str, ...] = (
    "date", "stream_title", "title", "artist", "vtuber",
    "video", "start", "end", "note", "verified",
)
CSV_NEWLINE = "\r\n"


def read_songs_csv(path: str | Path) -> list[dict[str, str]]:
    """Read a songs CSV as dictionaries without changing its on-disk content."""
    csv_path = Path(path)
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            return []
        return [
            {key: (value if value is not None else "") for key, value in row.items()}
            for row in reader
        ]


def append_rows(
    path: str | Path,
    rows: Iterable[Mapping[str, object]],
    fieldnames: Sequence[str] | None = None,
) -> int:
    """Append rows only; preserve existing bytes, header order, and CRLF endings.

    For a new/empty file, ``fieldnames`` is required unless it can be inferred
    from the first row. Existing files always keep their original header order.
    Extra keys are rejected rather than silently changing the public CSV schema.
    Returns the number of appended rows.
    """
    csv_path = Path(path)
    pending = list(rows)
    if not pending:
        return 0
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    exists_with_content = csv_path.exists() and csv_path.stat().st_size > 0
    if exists_with_content:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            existing_fields = next(reader, None)
        if not existing_fields:
            raise ValueError(f"CSV has no header: {csv_path}")
        columns = list(existing_fields)
    else:
        columns = list(fieldnames or pending[0].keys())
        if not columns:
            raise ValueError("fieldnames are required when creating an empty CSV")
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle, lineterminator=CSV_NEWLINE).writerow(columns)

    allowed = set(columns)
    for index, row in enumerate(pending):
        extra = set(row) - allowed
        if extra:
            raise ValueError(f"row {index} contains unknown CSV fields: {sorted(extra)}")

    # Append mode is deliberate: never deserialize/rewrite existing records.
    with csv_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=columns, extrasaction="raise",
            lineterminator=CSV_NEWLINE,
        )
        for row in pending:
            writer.writerow({key: _csv_value(row.get(key, "")) for key in columns})
    return len(pending)


def _csv_value(value: object) -> str:
    return "" if value is None else str(value)


def format_start(value: str | int | float | timedelta) -> str:
    """Normalize a timestamp to H:MM:SS (hours are not zero-padded)."""
    if isinstance(value, timedelta):
        total = value.total_seconds()
    elif isinstance(value, (int, float)):
        total = float(value)
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise ValueError("timestamp cannot be empty")
        parts = raw.split(":")
        if len(parts) not in (2, 3) or any(not part.isdigit() for part in parts):
            raise ValueError(f"invalid timestamp: {value!r}")
        nums = [int(part) for part in parts]
        if len(nums) == 2:
            minutes, seconds = nums
            if seconds >= 60:
                raise ValueError(f"seconds must be below 60: {value!r}")
            total = minutes * 60 + seconds
        else:
            hours, minutes, seconds = nums
            if minutes >= 60 or seconds >= 60:
                raise ValueError(f"minutes and seconds must be below 60: {value!r}")
            total = hours * 3600 + minutes * 60 + seconds
    else:
        raise TypeError(f"unsupported timestamp type: {type(value).__name__}")

    if total < 0:
        raise ValueError("timestamp cannot be negative")
    whole_seconds = int(total)
    hours, remainder = divmod(whole_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}"
