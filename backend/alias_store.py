"""Human-confirmed aliases; canonical targets are validated against public song CSVs."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from backend.standardizer import normalize_for_comparison

ALIAS_SCHEMA_VERSION = 1

def alias_path(data_dir: str | Path) -> Path:
    return Path(data_dir) / "aliases" / "aliases.json"

def _clear_cache(data_dir: str | Path) -> None:
    cache = Path(data_dir) / "cache" / "standardizer-cache.json"
    if cache.exists():
        cache.unlink()
    processed = Path(data_dir) / "cache" / "processed_run_ids.json"
    if processed.exists():
        processed.unlink()

def load_aliases(data_dir: str | Path) -> list[dict[str, Any]]:
    path = alias_path(data_dir)
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != ALIAS_SCHEMA_VERSION or not isinstance(payload.get("aliases"), list):
        raise ValueError("aliases.json schema is invalid")
    seen: set[str] = set(); output: list[dict[str, Any]] = []
    for item in payload["aliases"]:
        if not isinstance(item, dict):
            raise ValueError("each alias must be an object")
        source = str(item.get("source", "")).strip()
        canonical = str(item.get("canonical", "")).strip()
        key = normalize_for_comparison(source)
        if not key or not canonical:
            raise ValueError("alias source and canonical are required")
        if key in seen:
            raise ValueError(f"duplicate alias source: {source}")
        seen.add(key)
        output.append({**item, "source": source, "canonical": canonical, "artist": str(item.get("artist", "")).strip()})
    return output

def save_aliases(data_dir: str | Path, aliases: list[dict[str, Any]]) -> Path:
    path = alias_path(data_dir)
    normalized: dict[str, dict[str, Any]] = {}
    for item in aliases:
        if not isinstance(item, dict):
            raise ValueError("each alias must be an object")
        source = str(item.get("source", "")).strip()
        canonical = str(item.get("canonical", "")).strip()
        key = normalize_for_comparison(source)
        if not key or not canonical:
            raise ValueError("alias source and canonical are required")
        if key in normalized:
            raise ValueError(f"duplicate alias source: {source}")
        normalized[key] = {**item, "source": source, "canonical": canonical, "artist": str(item.get("artist", "")).strip()}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"schema_version": ALIAS_SCHEMA_VERSION, "aliases": list(normalized.values())}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    _clear_cache(data_dir)
    return path

def _validate_canonical(canonical: str, canonical_data_dir: str | Path | None) -> None:
    if canonical_data_dir is None:
        return
    from backend.canonical_store import build_canonical
    canonical_map, _ = build_canonical(canonical_data_dir)
    if normalize_for_comparison(canonical) not in canonical_map:
        raise ValueError("canonical title must exactly match a title in site/data/songs/*.csv")

def add_alias(data_dir: str | Path, source: str, canonical: str, *, artist: str = "", reviewed_from: str = "human_review", canonical_data_dir: str | Path | None = None) -> bool:
    source = source.strip(); canonical = canonical.strip()
    if not source or not canonical:
        raise ValueError("alias source and canonical are required")
    if len(source) > 300 or len(canonical) > 300 or len(artist) > 200 or "\n" in source or "\n" in canonical:
        raise ValueError("source/canonical must be <=300 single-line characters and artist <=200 characters")
    if normalize_for_comparison(source) == normalize_for_comparison(canonical):
        return False
    _validate_canonical(canonical, canonical_data_dir)
    aliases = load_aliases(data_dir); key = normalize_for_comparison(source)
    for item in aliases:
        if normalize_for_comparison(item["source"]) == key:
            if normalize_for_comparison(item["canonical"]) == normalize_for_comparison(canonical) and item.get("artist", "") == artist.strip():
                return False
            raise ValueError("alias source already maps to a different canonical title; use update")
    aliases.append({"source": source, "canonical": canonical, "artist": artist.strip(), "reviewed_from": reviewed_from})
    save_aliases(data_dir, aliases)
    return True

def update_alias(data_dir: str | Path, old_source: str, source: str, canonical: str, *, artist: str = "", canonical_data_dir: str | Path | None = None) -> bool:
    old_key = normalize_for_comparison(old_source)
    if not old_key:
        raise ValueError("old alias source is required")
    source = source.strip(); canonical = canonical.strip()
    if not source or not canonical:
        raise ValueError("alias source and canonical are required")
    if len(source) > 300 or len(canonical) > 300 or len(artist) > 200 or "\n" in source or "\n" in canonical:
        raise ValueError("source/canonical must be <=300 single-line characters and artist <=200 characters")
    _validate_canonical(canonical, canonical_data_dir)
    aliases = load_aliases(data_dir)
    index = next((i for i, item in enumerate(aliases) if normalize_for_comparison(item["source"]) == old_key), None)
    if index is None:
        raise ValueError("alias to update was not found")
    new_key = normalize_for_comparison(source)
    if any(i != index and normalize_for_comparison(item["source"]) == new_key for i, item in enumerate(aliases)):
        raise ValueError("another alias already uses this source")
    aliases[index] = {**aliases[index], "source": source, "canonical": canonical, "artist": artist.strip(), "reviewed_from": "manual_admin"}
    save_aliases(data_dir, aliases)
    return True

def delete_alias(data_dir: str | Path, source: str) -> bool:
    key = normalize_for_comparison(source)
    if not key:
        raise ValueError("alias source is required")
    aliases = load_aliases(data_dir)
    kept = [item for item in aliases if normalize_for_comparison(item["source"]) != key]
    if len(kept) == len(aliases):
        raise ValueError("alias to delete was not found")
    save_aliases(data_dir, kept)
    return True

def build_alias_map(data_dir: str | Path) -> dict[str, str]:
    return {item["source"]: item["canonical"] for item in load_aliases(data_dir)}
