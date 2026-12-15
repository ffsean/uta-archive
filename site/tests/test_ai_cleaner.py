import unittest

from backend.ai_cleaner import clean_batch


class AICleanerDisabledTests(unittest.TestCase):
    def test_empty_batch(self):
        self.assertEqual(clean_batch([]), [])

    def test_records_pass_through_unchanged(self):
        rows = [
            {"content": "03:20 雑訊 / 原始歌名", "username": "viewer-a"},
            {"content": "05:10 another row", "username": "viewer-b"},
        ]
        result = clean_batch(rows)
        self.assertEqual(result, rows)
        self.assertIs(result[0], rows[0])
        self.assertIs(result[1], rows[1])

    def test_does_not_mutate_input(self):
        row = {"content": "original", "title": ""}
        before = row.copy()
        clean_batch([row])
        self.assertEqual(row, before)

    def test_preserves_order(self):
        rows = [{"id": n} for n in range(5)]
        self.assertEqual([r["id"] for r in clean_batch(rows)], list(range(5)))

    def test_accepts_generator(self):
        rows = ({"id": n} for n in range(3))
        self.assertEqual(clean_batch(rows), [{"id": 0}, {"id": 1}, {"id": 2}])

    def test_accepts_tuple(self):
        rows = ({"id": 1}, {"id": 2})
        self.assertEqual(clean_batch(rows), [{"id": 1}, {"id": 2}])

    def test_rejects_string(self):
        with self.assertRaises(TypeError):
            clean_batch("not a batch")

    def test_rejects_single_mapping(self):
        with self.assertRaises(TypeError):
            clean_batch({"content": "single row"})

    def test_rejects_non_iterable(self):
        with self.assertRaises(TypeError):
            clean_batch(None)

    def test_rejects_non_mapping_record(self):
        with self.assertRaisesRegex(TypeError, r"records\[1\]"):
            clean_batch([{"id": 1}, "bad row"])

    def test_does_not_add_ai_fields(self):
        row = {"content": "raw text"}
        result = clean_batch([row])
        self.assertEqual(set(result[0].keys()), {"content"})

    def test_noop_keeps_raw_source(self):
        raw = "歌名（補充資訊）"
        result = clean_batch([{"content": raw}])
        self.assertEqual(result[0]["content"], raw)


if __name__ == "__main__":
    unittest.main()
