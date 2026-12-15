"""Human review queue processor for data/pending/publish-pending.jsonl.

Records remain in the queue until an approval is actually published (or
recognized as an already-published duplicate), or until explicitly rejected.
The browser never writes repository files; this module runs inside Actions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from backend.publisher import publish


def record_id(line: str, occurrence: int = 0) -> str:
    """Stable ID for one exact JSONL line and its occurrence among duplicates."""
    payload = f"{line}\n#{occurrence}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _load_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line.rstrip("\r\n") for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _unwrap(item: dict[str, Any]) -> dict[str, Any]:
    # publisher can wrap invalid rows in {reason, result}; expose the inner
    # publish result when available while retaining outer metadata separately.
    inner = item.get("result")
    return inner if isinstance(inner, dict) else item


def process_review(data_dir: str | Path, *, target_id: str, decision: str,
                   title: str = "", artist: str = "", add_to_alias: bool = False, site_data_dir: str | Path | None = None) -> dict[str, Any]:
    if decision not in {"approve", "reject"}:
        raise ValueError("decision must be approve or reject")
    if not target_id or len(target_id) != 64 or any(c not in "0123456789abcdef" for c in target_id):
        raise ValueError("invalid review_id")
    if decision == "approve" and not title.strip():
        raise ValueError("approved song title cannot be empty")
    if len(title) > 300 or len(artist) > 200:
        raise ValueError("title must be <=300 characters and artist <=200 characters")

    root = Path(data_dir)
    public_root = Path(site_data_dir) if site_data_dir is not None else (root / "site" / "data" if (root / "site" / "data").exists() else root)
    pending_dir = root / "pending"
    queue_path = pending_dir / "publish-pending.jsonl"
    lines = _load_lines(queue_path)
    occurrences: dict[str, int] = defaultdict(int)
    found_index = -1
    found_item: dict[str, Any] | None = None
    for index, line in enumerate(lines):
        occurrence = occurrences[line]
        occurrences[line] += 1
        current_id = record_id(line, occurrence)
        if current_id == target_id:
            found_index = index
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"pending line {index + 1} is invalid JSON") from exc
            if not isinstance(value, dict):
                raise ValueError(f"pending line {index + 1} is not an object")
            found_item = value
            break
    if found_item is None:
        raise ValueError("pending record not found; refresh the review list")

    result = _unwrap(found_item)
    audit_row = result.get("row", {})
    if decision == "approve":
        row = result.get("row")
        if not isinstance(row, dict):
            raise ValueError("pending record has no editable song row")
        updated = dict(result)
        updated_row = dict(row)
        updated_row["title"] = title.strip()
        updated_row["artist"] = artist.strip()
        updated["row"] = updated_row
        updated["status"] = "ready"
        audit_row = updated_row
        summary = publish([updated], data_dir=public_root, pending_dir=pending_dir / "failed-review-attempts")
        if summary.get("published", 0) == 0 and summary.get("skipped_duplicates", 0) == 0:
            raise RuntimeError("record could not be published; it remains in pending")
        outcome = "approved" if summary.get("published", 0) else "duplicate_skipped"
    else:
        summary = {"published": 0, "skipped_duplicates": 0}
        outcome = "rejected"

    alias_added = False
    if decision == "approve" and add_to_alias:
        from backend.alias_store import add_alias
        pending_info = result.get("pending") if isinstance(result.get("pending"), dict) else {}
        source_info = pending_info.get("source") if isinstance(pending_info.get("source"), dict) else {}
        source_alias = str(result.get("song_name") or source_info.get("song_name") or "").strip()
        if source_alias and title.strip():
            alias_added = add_alias(root, source_alias, title.strip(), artist=artist, reviewed_from="human_review", canonical_data_dir=public_root)

    # Append an audit record before removing the queue entry. A failed append
    # leaves the original pending line intact.
    pending_dir.mkdir(parents=True, exist_ok=True)
    audit_path = pending_dir / "reviewed.jsonl"
    audit = {
        "review_id": target_id,
        "decision": decision,
        "outcome": outcome,
        "alias_added": alias_added,
        "row": audit_row,
        "raw_content": (result.get("pending") or {}).get("raw_content", "") if isinstance(result.get("pending"), dict) else "",
        "reviewed_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    with audit_path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(audit, ensure_ascii=False, sort_keys=True) + "\n")

    remaining = lines[:found_index] + lines[found_index + 1:]
    temp = queue_path.with_suffix(".jsonl.tmp")
    temp.write_text("".join(line + "\n" for line in remaining), encoding="utf-8", newline="\n")
    temp.replace(queue_path)
    return {"decision": decision, "outcome": outcome, "alias_added": alias_added, **summary, "remaining": len(remaining)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review one pending song record")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--site-data-dir", default="site/data")
    parser.add_argument("--review-id", required=True)
    parser.add_argument("--decision", choices=("approve", "reject"), required=True)
    parser.add_argument("--title", default="")
    parser.add_argument("--artist", default="")
    parser.add_argument("--add-to-alias", action="store_true")
    args = parser.parse_args(argv)
    result = process_review(args.data_dir, target_id=args.review_id,
                            decision=args.decision, title=args.title, artist=args.artist, add_to_alias=args.add_to_alias, site_data_dir=args.site_data_dir)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
