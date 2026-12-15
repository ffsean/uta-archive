import csv
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.common import SONG_FIELDS, append_rows, format_start, read_songs_csv


class ReadSongsCsvTests(unittest.TestCase):
    def test_reads_header_and_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "songs.csv"
            path.write_bytes(b"title,artist\r\nSong,A\r\n")
            self.assertEqual(read_songs_csv(path), [{"title": "Song", "artist": "A"}])

    def test_missing_file_returns_empty_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(read_songs_csv(Path(tmp) / "missing.csv"), [])

    def test_utf8_bom_is_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "songs.csv"
            path.write_text("\ufefftitle\r\n歌曲\r\n", encoding="utf-8")
            self.assertEqual(read_songs_csv(path), [{"title": "歌曲"}])


class AppendRowsTests(unittest.TestCase):
    def test_appends_without_modifying_existing_bytes_or_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "songs.csv"
            original = b"title,artist\r\nold,A\r\n"
            path.write_bytes(original)
            count = append_rows(path, [{"title": "new", "artist": "B"}])
            self.assertEqual(count, 1)
            result = path.read_bytes()
            self.assertTrue(result.startswith(original))
            self.assertEqual(result[len(original):], b"new,B\r\n")

    def test_keeps_existing_header_order_and_fills_missing_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "songs.csv"
            path.write_bytes(b"artist,title\r\nA,old\r\n")
            append_rows(path, [{"title": "new"}])
            self.assertEqual(path.read_bytes(), b"artist,title\r\nA,old\r\n,new\r\n")

    def test_creates_file_with_site_song_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "songs.csv"
            row = {field: "" for field in SONG_FIELDS}
            row["title"] = "Song"
            append_rows(path, [row], fieldnames=SONG_FIELDS)
            with path.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(reader.fieldnames, list(SONG_FIELDS))
                self.assertEqual(next(reader)["title"], "Song")
            self.assertIn(b"\r\n", path.read_bytes())

    def test_empty_append_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "songs.csv"
            self.assertEqual(append_rows(path, []), 0)
            self.assertFalse(path.exists())

    def test_rejects_unknown_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "songs.csv"
            path.write_bytes(b"title\r\nold\r\n")
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                append_rows(path, [{"title": "new", "unexpected": "x"}])
            self.assertEqual(path.read_bytes(), before)


class FormatStartTests(unittest.TestCase):
    def test_formats_seconds_and_common_timestamp_forms(self):
        self.assertEqual(format_start(8), "0:00:08")
        self.assertEqual(format_start("08:09"), "0:08:09")
        self.assertEqual(format_start("1:02:03"), "1:02:03")
        self.assertEqual(format_start("0:08:00"), "0:08:00")

    def test_formats_long_durations(self):
        self.assertEqual(format_start(360000), "100:00:00")

    def test_accepts_timedelta(self):
        self.assertEqual(format_start(timedelta(minutes=2, seconds=5)), "0:02:05")

    def test_rejects_invalid_or_negative_values(self):
        for value in ("", "abc", "1:60", "1:60:00", "1:02:60", "-1:00", -1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                format_start(value)


if __name__ == "__main__":
    unittest.main()
