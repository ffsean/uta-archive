import csv
import json
import tempfile
import unittest
from pathlib import Path

from backend.data_validator import SONG_COLUMNS, VTUBER_COLUMNS, validate_all


class DataValidatorTests(unittest.TestCase):
    def make_site(self, root: Path):
        (root / "songs").mkdir(parents=True)
        with (root / "vtubers.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\r\n")
            w.writerow(VTUBER_COLUMNS)
            w.writerow(["artist1", "Artist", "", "UC123", "", ""])
        with (root / "songs" / "artist1.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\r\n")
            w.writerow(SONG_COLUMNS)
            w.writerow(["2025-01-02", "Stream", "Song", "Singer", "artist1", "abcdefghijk", "0:08:00", "", "", ""])
        with (root / "songs.csv").open("w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerow(SONG_COLUMNS)
        with (root / "covers.csv").open("w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerow(["date", "title", "artist", "vtuber", "video", "start", "end", "note", "verified"])
        (root / "index.json").write_text(json.dumps(["songs/artist1.csv", "songs.csv"]), encoding="utf-8")

    def test_valid_site_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.make_site(root)
            result = validate_all(root)
            self.assertTrue(result["ok"], result["issues"])
            self.assertEqual(result["rows_checked"], 2)

    def test_header_mismatch_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.make_site(root)
            (root / "vtubers.csv").write_text("wrong,header\n", encoding="utf-8")
            result = validate_all(root)
            self.assertIn("header_mismatch", {x["code"] for x in result["issues"]})

    def test_invalid_date_and_start_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.make_site(root)
            p = root / "songs" / "artist1.csv"
            with p.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f); w.writerow(SONG_COLUMNS)
                w.writerow(["2025/99/99", "Stream", "Song", "", "artist1", "abcdefghijk", "8:99:00", "", "", ""])
            result = validate_all(root)
            codes = {x["code"] for x in result["issues"]}
            self.assertIn("invalid_date", codes)
            self.assertIn("invalid_start", codes)

    def test_missing_indexed_file_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.make_site(root)
            (root / "index.json").write_text('["songs/nope.csv"]', encoding="utf-8")
            result = validate_all(root)
            self.assertIn("index_file_missing", {x["code"] for x in result["issues"]})

    def test_unknown_vtuber_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.make_site(root)
            p = root / "songs" / "artist1.csv"
            with p.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f); w.writerow(SONG_COLUMNS)
                w.writerow(["2025-01-02", "Stream", "Song", "", "missing", "abcdefghijk", "0:08:00", "", "", ""])
            result = validate_all(root)
            self.assertIn("unknown_vtuber", {x["code"] for x in result["issues"]})

    def test_empty_artist_and_end_are_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.make_site(root)
            result = validate_all(root)
            self.assertNotIn("empty_artist", {x["code"] for x in result["issues"]})
            self.assertNotIn("empty_end", {x["code"] for x in result["issues"]})


if __name__ == "__main__":
    unittest.main()
