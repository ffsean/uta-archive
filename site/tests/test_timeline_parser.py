import unittest
from backend.timeline_parser import (
    parse_time_line, parse_comment, parse_comments, parse_description,
    extract_setlist_from_description, clean_and_filter_setlist,
    parse_time_to_seconds, looks_like_song_line,
)


class TestTimeLineFormats(unittest.TestCase):
    def test_required_formats(self):
        cases = {
            '03:20 歌名': ('03:20', '', '歌名'),
            '[03:20] 歌名': ('03:20', '', '歌名'),
            '1. 03:20 歌名': ('03:20', '', '歌名'),
            '1) 03:20 歌名': ('03:20', '', '歌名'),
            '[1] 03:20 歌名': ('03:20', '', '歌名'),
            '03:20 - 05:40 歌名': ('03:20', '05:40', '歌名'),
            '1:03:20 歌名': ('1:03:20', '', '歌名'),
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                row = parse_time_line(source)
                self.assertIsNotNone(row)
                self.assertEqual((row['start'], row['end'], row['content']), expected)

    def test_range_separators(self):
        for sep in ('-', '〜', '～', 'ー'):
            self.assertEqual(parse_time_line(f'03:20 {sep} 05:40 Song')['end'], '05:40')

    def test_invalid_times(self):
        self.assertIsNone(parse_time_line('03:99 Song'))
        self.assertIsNone(parse_time_line('05:40 - 03:20 Song'))
        self.assertIsNone(parse_time_line('12345:67 Song'))
        self.assertIsNone(parse_time_line('not a timestamp'))
        self.assertIsNone(parse_time_line(None))

    def test_time_conversion(self):
        self.assertEqual(parse_time_to_seconds('03:20'), 200)
        self.assertEqual(parse_time_to_seconds('1:03:20'), 3800)
        self.assertIsNone(parse_time_to_seconds('1:75:00'))


class TestComments(unittest.TestCase):
    def test_requires_three_valid_timestamps(self):
        text = '00:10 A\n01:20 B'
        self.assertEqual(parse_comment(text, 'viewer'), [])

    def test_three_rows_and_username(self):
        text = '00:10 A\n01:20 B\n02:30 C'
        rows = parse_comment(text, 'viewer')
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row['username'] == 'viewer' for row in rows))
        self.assertEqual(rows[0]['timestamp'], '00:10')

    def test_start_end_content_not_misassigned(self):
        text = '00:10 - 00:50 Song A\n01:20 Song B\n02:30 Song C'
        rows = parse_comment(text, 'viewer')
        self.assertEqual(rows[0]['timestamp'], '00:10')
        self.assertEqual(rows[0]['end_timestamp'], '00:50')
        self.assertEqual(rows[0]['content'], 'Song A')

    def test_duplicate_within_and_across_comments(self):
        block = '00:10 A\n01:20 B\n02:30 C\n00:10 A'
        self.assertEqual(len(parse_comment(block)), 3)
        rows = parse_comments([{'text': block, 'username': 'a'}, {'text': block, 'username': 'b'}])
        self.assertEqual(len(rows), 3)

    def test_accepts_original_textdisplay_shape(self):
        rows = parse_comments([{'textDisplay': '00:10 A\n01:20 B\n02:30 C', 'authorDisplayName': 'N'}])
        self.assertEqual(rows[0]['username'], 'N')


class TestDescription(unittest.TestCase):
    def test_extract_setlist(self):
        desc = 'Intro\n\nセットリスト：\n00:10 Song A\n01:20 Song B\n\nOther section'
        self.assertIn('00:10 Song A', extract_setlist_from_description(desc))
        self.assertNotIn('Other section', extract_setlist_from_description(desc))

    def test_stop_marker(self):
        desc = 'Setlist:\n00:10 Song A\n01:20 Song B\nお借りした音源\ncredit'
        result = extract_setlist_from_description(desc)
        self.assertNotIn('お借りした音源', result)
        self.assertNotIn('credit', result)

    def test_filter_links_and_parse_rows(self):
        desc = 'Setlist:\n00:10 Song A\n01:20 Song B\n02:30 Song C\nhttps://example.com'
        rows = parse_description(desc)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]['timestamp'], '00:10')
        self.assertEqual(rows[0]['content'], 'Song A')

    def test_non_timestamp_candidate_line(self):
        self.assertTrue(looks_like_song_line('Song A - Singer'))
        self.assertEqual(parse_description('Setlist:\nSong A - Singer')[0]['content'], 'Song A - Singer')

    def test_empty_and_non_setlist(self):
        self.assertEqual(parse_description(''), [])
        self.assertEqual(parse_description('No setlist here'), [])
        self.assertEqual(clean_and_filter_setlist('https://x.test\nSong A'), 'Song A')


if __name__ == '__main__':
    unittest.main()
