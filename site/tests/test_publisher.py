import csv
import json
import tempfile
import unittest
from pathlib import Path

from backend.publisher import publish, SONG_COLUMNS, VTUBER_COLUMNS


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / "songs").mkdir(parents=True)
        with (self.data / "vtubers.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=VTUBER_COLUMNS, lineterminator="\r\n")
            w.writeheader()
            w.writerow(dict(id="artist-a", name="Artist A", reading="", channel_id="UC_A", color="", note=""))
        with (self.data / "songs" / "artist-a.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=SONG_COLUMNS, lineterminator="\r\n")
            w.writeheader()
            w.writerow(dict(date="2024-01-01", stream_title="old", title="Old Song", artist="A", vtuber="artist-a", video="OLDVID", start="0:01:00", end="", note="", verified=""))
        (self.data / "index.json").write_text('[\n  "songs/artist-a.csv"\n]\n', encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def row(self, video, start, title, vtuber="artist-a"):
        return dict(date="2025-02-03", stream_title="new stream", title=title, artist="Singer", vtuber=vtuber, video=video, start=start, end="", note="", verified="")

    def test_appends_with_site_column_order_and_crlf(self):
        result = publish([{"row": self.row("NEW1", "0:02:00", "Song 1")}], data_dir=self.data)
        self.assertEqual(result["published"], 1)
        raw = (self.data / "songs/artist-a.csv").read_bytes()
        self.assertIn(b"\r\n", raw)
        with (self.data / "songs/artist-a.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(list(rows[0].keys()), SONG_COLUMNS)
        self.assertEqual(len(rows), 2)

    def test_existing_video_is_skipped_whole(self):
        result = publish([{"row": self.row("OLDVID", "0:09:00", "Another song")}], data_dir=self.data)
        self.assertEqual(result["skipped_duplicates"], 1)
        self.assertEqual(result["published"], 0)

    def test_same_batch_duplicate_key_keeps_first(self):
        items = [{"row": self.row("NEW2", "0:02:00", "Song")}, {"row": self.row("NEW2", "0:02:00", "Song")}]
        result = publish(items, data_dir=self.data)
        self.assertEqual(result["published"], 1)
        self.assertEqual(result["skipped_duplicates"], 1)

    def test_same_new_video_different_songs_are_kept(self):
        items = [{"row": self.row("NEW3", "0:02:00", "Song A")}, {"row": self.row("NEW3", "0:04:00", "Song B")}]
        result = publish(items, data_dir=self.data)
        self.assertEqual(result["published"], 2)

    def test_same_song_different_new_videos_are_kept(self):
        items = [{"row": self.row("NEW4", "0:02:00", "Same")}, {"row": self.row("NEW5", "0:02:00", "Same")}]
        result = publish(items, data_dir=self.data)
        self.assertEqual(result["published"], 2)

    def test_non_ready_goes_to_pending(self):
        result = publish([{"status": "uncertain", "raw": "unparsed"}], data_dir=self.data)
        self.assertEqual(result["pending"], 1)
        self.assertTrue((self.data / "pending/publish-pending.jsonl").exists())

    def test_missing_key_goes_to_pending(self):
        result = publish([{"row": self.row("NEW6", "", "No timestamp")}], data_dir=self.data)
        self.assertEqual(result["pending"], 1)

    def test_unknown_channel_creates_vtuber_song_file_and_index(self):
        item = {"row": self.row("NEW7", "0:03:00", "Song", vtuber=""), "channel": {"channel_id": "UC_NEW", "name": "New Artist"}}
        result = publish([item], data_dir=self.data)
        self.assertEqual(result["new_channels"], 1)
        self.assertTrue((self.data / "songs/new-artist.csv").exists())
        with (self.data / "vtubers.csv").open(encoding="utf-8") as handle:
            vtubers = list(csv.DictReader(handle))
        self.assertEqual(len(vtubers), 2)
        self.assertIn("songs/new-artist.csv", json.loads((self.data / "index.json").read_text()))

    def test_unknown_channel_without_name_goes_pending(self):
        item = {"row": self.row("NEW8", "0:03:00", "Song", vtuber=""), "channel": {"channel_id": "UC_NEW"}}
        result = publish([item], data_dir=self.data)
        self.assertEqual(result["pending"], 1)
        self.assertEqual(result["new_channels"], 0)

    def test_missing_channel_mapping_goes_pending(self):
        item = {"row": self.row("NEW9", "0:03:00", "Song", vtuber="unknown-id")}
        result = publish([item], data_dir=self.data)
        self.assertEqual(result["pending"], 1)

    def test_index_not_duplicated_for_existing_artist_file(self):
        result = publish([{"row": self.row("NEW10", "0:03:00", "Song")}], data_dir=self.data)
        index = json.loads((self.data / "index.json").read_text())
        self.assertEqual(index.count("songs/artist-a.csv"), 1)
        self.assertEqual(result["published"], 1)

    def test_invalid_index_fails_loudly(self):
        (self.data / "index.json").write_text("not-json", encoding="utf-8")
        with self.assertRaises(ValueError):
            publish([], data_dir=self.data)

    def test_existing_song_rows_are_not_rewritten(self):
        path = self.data / "songs/artist-a.csv"
        before = path.read_bytes()
        publish([{"row": self.row("NEW11", "0:03:00", "Song")}], data_dir=self.data)
        after = path.read_bytes()
        self.assertTrue(after.startswith(before))

    def test_multiple_results_type_validation(self):
        with self.assertRaises(TypeError):
            publish(["not-a-record"], data_dir=self.data)


if __name__ == "__main__":
    unittest.main()
