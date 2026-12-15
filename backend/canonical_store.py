"""Canonical index derived from the public website song CSVs; never persisted separately."""
from pathlib import Path
import csv
from backend.standardizer import build_dictionaries

def build_canonical(data_dir: str | Path):
    rows=[]
    songs=Path(data_dir)/"songs"
    if songs.exists():
        for path in sorted(songs.glob("*.csv")):
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                rows.extend(dict(row) for row in csv.DictReader(handle))
    return build_dictionaries(rows)
