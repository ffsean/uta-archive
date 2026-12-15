import unittest

from backend.duplicate_checker import (
    build_existing_index,
    deduplicate_rows,
    duplicate_key,
    is_duplicate,
)


def row(video="video-A", start="0:08:00", title="Song A", **extra):
    return {"video": video, "start": start, "title": title, **extra}


class DuplicateKeyTests(unittest.TestCase):
    def test_key_uses_plan_fields_in_order(self):
        self.assertEqual(duplicate_key(row()), ("video-A", "0:08:00", "Song A"))

    def test_key_strips_outer_whitespace(self):
        self.assertEqual(
            duplicate_key(row(video=" video-A ", start=" 0:08:00 ", title=" Song A ")),
            ("video-A", "0:08:00", "Song A"),
        )

    def test_incomplete_key_returns_none(self):
        self.assertIsNone(duplicate_key({"video": "v", "start": "0:01:00", "title": ""}))

    def test_non_mapping_row_raises(self):
        with self.assertRaises(TypeError):
            duplicate_key("not a row")


class ExistingCsvTests(unittest.TestCase):
    def test_existing_video_is_skipped_even_for_new_song(self):
        existing = [row(video="published-video", title="Old Song")]
        self.assertTrue(is_duplicate(row(video="published-video", title="Different Song"), existing))

    def test_exact_key_is_duplicate(self):
        existing = [row()]
        self.assertTrue(is_duplicate(row(), existing))

    def test_same_song_in_different_video_is_not_duplicate(self):
        existing = [row(video="video-A")]
        self.assertFalse(is_duplicate(row(video="video-B"), existing))

    def test_same_video_different_song_without_published_video_is_not_duplicate(self):
        self.assertFalse(is_duplicate(row(title="Song B"), []))

    def test_indexes_can_be_supplied(self):
        videos, keys = build_existing_index([row()])
        self.assertTrue(is_duplicate(row(), existing_videos=videos, existing_keys=keys))

    def test_incomplete_candidate_is_not_silently_marked_duplicate(self):
        self.assertFalse(is_duplicate({"video": "v", "start": "", "title": "Song"}, [row(video="v")]))


class BatchTests(unittest.TestCase):
    def test_same_video_can_contribute_multiple_distinct_songs(self):
        a = row(title="Song A")
        b = row(title="Song B")
        self.assertEqual(deduplicate_rows([a, b]), [a, b])

    def test_repeated_exact_key_in_batch_is_removed(self):
        a = row()
        duplicate = row()
        b = row(title="Song B")
        self.assertEqual(deduplicate_rows([a, duplicate, b]), [a, b])

    def test_published_video_rows_are_all_removed(self):
        existing = [row(video="done-video")]
        incoming = [row(video="done-video", title="Song A"), row(video="done-video", title="Song B"), row(video="new-video")]
        self.assertEqual(deduplicate_rows(incoming, existing), [incoming[-1]])

    def test_same_song_in_two_new_videos_is_kept(self):
        a = row(video="video-A", title="Song A")
        b = row(video="video-B", title="Song A")
        self.assertEqual(deduplicate_rows([a, b]), [a, b])

    def test_incomplete_rows_are_preserved_for_later_validation(self):
        incomplete = {"video": "v", "start": "", "title": "Song"}
        self.assertEqual(deduplicate_rows([incomplete]), [incomplete])

    def test_invalid_batch_shape_raises(self):
        with self.assertRaises(TypeError):
            deduplicate_rows("not rows")

    def test_non_mapping_batch_item_raises(self):
        with self.assertRaises(TypeError):
            deduplicate_rows([row(), "bad"])


if __name__ == "__main__":
    unittest.main()
