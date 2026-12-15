import json
import tempfile
import unittest
from pathlib import Path

from backend.review import process_review, record_id


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'pending').mkdir()
        (self.root / 'songs').mkdir()
        (self.root / 'vtubers.csv').write_text(
            'id,name,reading,channel_id,color,note\r\nartist,Artist,,, ,\r\n', encoding='utf-8'
        )
        (self.root / 'index.json').write_text('[]\n', encoding='utf-8')
        (self.root / 'songs' / 'artist.csv').write_text(
            'date,stream_title,title,artist,vtuber,video,start,end,note,verified\r\n', encoding='utf-8'
        )
        self.item = {
            'status': 'pending',
            'song_name': '原始歌名',
            'row': {'date': '2026-01-02', 'stream_title': '歌回', 'title': '候選歌名',
                    'artist': '', 'vtuber': 'artist', 'video': 'video123', 'start': '0:08:00',
                    'end': '', 'note': '', 'verified': ''},
            'channel': {},
            'pending': {'raw_content': '08:00 候選歌名', 'reason': 'needs_review', 'source': {'content': '08:00 候選歌名'}}
        }
        self.line = json.dumps(self.item, ensure_ascii=False, sort_keys=True)
        (self.root / 'pending' / 'publish-pending.jsonl').write_text(self.line + '\n', encoding='utf-8')
        self.rid = record_id(self.line, 0)

    def tearDown(self):
        self.tmp.cleanup()

    def test_approve_publishes_edited_song(self):
        result = process_review(self.root, target_id=self.rid, decision='approve', title='正確歌名', artist='歌手')
        self.assertEqual(result['published'], 1)
        rows = (self.root / 'songs' / 'artist.csv').read_text(encoding='utf-8')
        self.assertIn('正確歌名', rows)
        self.assertIn('歌手', rows)
        self.assertEqual((self.root / 'pending' / 'publish-pending.jsonl').read_text(), '')

    def test_approve_audits_edited_values(self):
        process_review(self.root, target_id=self.rid, decision='approve', title='改正歌名', artist='')
        audit = json.loads((self.root / 'pending' / 'reviewed.jsonl').read_text().splitlines()[0])
        self.assertEqual(audit['row']['title'], '改正歌名')
        self.assertEqual(audit['outcome'], 'approved')

    def test_reject_keeps_audit_and_does_not_publish(self):
        result = process_review(self.root, target_id=self.rid, decision='reject')
        self.assertEqual(result['outcome'], 'rejected')
        self.assertEqual(len((self.root / 'songs' / 'artist.csv').read_text().splitlines()), 1)
        audit = json.loads((self.root / 'pending' / 'reviewed.jsonl').read_text().splitlines()[0])
        self.assertEqual(audit['decision'], 'reject')
        self.assertIn('08:00', audit['raw_content'])

    def test_repeated_identical_lines_get_distinct_ids(self):
        self.assertNotEqual(record_id(self.line, 0), record_id(self.line, 1))

    def test_nonconsecutive_identical_lines_are_counted(self):
        path = self.root / 'pending' / 'publish-pending.jsonl'
        other = json.dumps({'status': 'pending', 'row': {}}, sort_keys=True)
        path.write_text(self.line + '\n' + other + '\n' + self.line + '\n', encoding='utf-8')
        second_id = record_id(self.line, 1)
        process_review(self.root, target_id=second_id, decision='reject')
        remaining = path.read_text(encoding='utf-8').splitlines()
        self.assertEqual(remaining.count(self.line), 1)

    def test_missing_record_fails_without_mutation(self):
        before = (self.root / 'pending' / 'publish-pending.jsonl').read_text()
        with self.assertRaisesRegex(ValueError, 'not found'):
            process_review(self.root, target_id='0' * 64, decision='reject')
        self.assertEqual((self.root / 'pending' / 'publish-pending.jsonl').read_text(), before)

    def test_invalid_decision_rejected(self):
        with self.assertRaisesRegex(ValueError, 'decision'):
            process_review(self.root, target_id=self.rid, decision='maybe')

    def test_approval_requires_title(self):
        with self.assertRaisesRegex(ValueError, 'title'):
            process_review(self.root, target_id=self.rid, decision='approve', title=' ')

    def test_invalid_review_id_rejected(self):
        with self.assertRaisesRegex(ValueError, 'review_id'):
            process_review(self.root, target_id='not-an-id', decision='reject')

    def test_approval_preserves_raw_content_in_audit(self):
        process_review(self.root, target_id=self.rid, decision='approve', title='正確歌名')
        audit = json.loads((self.root / 'pending' / 'reviewed.jsonl').read_text().splitlines()[0])
        self.assertEqual(audit['raw_content'], '08:00 候選歌名')


    def test_approval_can_add_human_confirmed_alias(self):
        cache_dir = self.root / 'cache'; cache_dir.mkdir()
        cache_file = cache_dir / 'standardizer-cache.json'; cache_file.write_text('{"old": {}}', encoding='utf-8')
        result = process_review(self.root, target_id=self.rid, decision='approve', title='正式歌名', artist='歌手', add_to_alias=True)
        aliases = json.loads((self.root / 'aliases' / 'aliases.json').read_text(encoding='utf-8'))
        self.assertEqual(aliases['aliases'][0]['source'], '原始歌名')
        self.assertEqual(aliases['aliases'][0]['canonical'], '正式歌名')
        self.assertTrue(result['alias_added'])
        self.assertFalse(cache_file.exists())

    def test_alias_is_not_added_when_checkbox_is_off(self):
        process_review(self.root, target_id=self.rid, decision='approve', title='正式歌名', add_to_alias=False)
        self.assertFalse((self.root / 'aliases' / 'aliases.json').exists())

    def test_approved_row_is_appended_with_crlf(self):
        process_review(self.root, target_id=self.rid, decision='approve', title='正確歌名')
        raw = (self.root / 'songs' / 'artist.csv').read_bytes()
        self.assertIn(b'\r\n', raw)
        self.assertNotIn(b'\n', raw.replace(b'\r\n', b''))


if __name__ == '__main__':
    unittest.main()
