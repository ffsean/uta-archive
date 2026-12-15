from __future__ import annotations
import json
import tempfile
import unittest
from pathlib import Path

from backend.main import (
    build_parser, load_channel_config, read_jsonl, write_jsonl,
    _standardized_to_publish_result, main,
)


class MainTests(unittest.TestCase):
    def test_load_channel_config_array_and_playlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'channels.json'
            path.write_text(json.dumps([
                {'channel_id': 'UC123', 'name': 'Channel'},
                {'playlist': 'https://www.youtube.com/playlist?list=PLABC,all'},
            ]), encoding='utf-8')
            result = load_channel_config(path)
        self.assertEqual(result[0]['channel_id'], 'UC123')
        self.assertEqual(result[1]['playlist_id'], 'PLABC')

    def test_load_channel_config_wrapped_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'channels.json'
            path.write_text(json.dumps({'channels': ['UCabc']}), encoding='utf-8')
            self.assertEqual(load_channel_config(path)[0]['channel_id'], 'UCabc')

    def test_reject_invalid_channel_config_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'channels.json'
            path.write_text('[{}]', encoding='utf-8')
            with self.assertRaises(ValueError):
                load_channel_config(path)

    def test_jsonl_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'records.jsonl'
            self.assertEqual(write_jsonl(path, [{'content': '歌名'}, {'content': '第二首'}]), 2)
            self.assertEqual(read_jsonl(path), [{'content': '歌名'}, {'content': '第二首'}])

    def test_jsonl_rejects_non_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bad.jsonl'
            path.write_text('[1]\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                read_jsonl(path)

    def test_jsonl_reports_line_number_for_bad_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bad.jsonl'
            path.write_text('{}\nnope\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'bad.jsonl:2'):
                read_jsonl(path)

    def test_standardized_result_ready_and_maps_site_fields(self):
        result = _standardized_to_publish_result({
            'output_type': 'processed', 'standard_song': 'Song', 'standard_artist': 'Artist',
            'date': '2026-12-01', 'video_title': 'Live', 'video_id': 'vid',
            'timestamp': '8:05', 'channel_id': 'UC1', 'channel_name': 'Name', 'content': 'raw',
        })
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['row']['start'], '0:08:05')
        self.assertEqual(result['row']['title'], 'Song')
        self.assertEqual(result['row']['artist'], 'Artist')
        self.assertEqual(result['row']['video'], 'vid')
        self.assertEqual(result['channel']['channel_id'], 'UC1')
        self.assertEqual(result['pending']['raw_content'], 'raw')

    def test_unresolved_or_invalid_timestamp_routes_pending(self):
        result = _standardized_to_publish_result({
            'output_type': 'processed', 'standard_song': 'Song', 'timestamp': 'bad',
        })
        self.assertEqual(result['status'], 'pending')

    def test_review_output_routes_pending(self):
        result = _standardized_to_publish_result({
            'output_type': 'review', 'standard_song': 'Song', 'timestamp': '1:02',
        })
        self.assertEqual(result['status'], 'pending')

    def test_cli_has_three_commands(self):
        parser = build_parser()
        self.assertEqual(set(parser._subparsers._group_actions[0].choices), {'scan', 'standardize', 'publish', 'validate'})

    def test_main_help(self):
        with self.assertRaises(SystemExit) as caught:
            main(['--help'])
        self.assertEqual(caught.exception.code, 0)


if __name__ == '__main__':
    unittest.main()


class ScanDefaultOutputTests(unittest.TestCase):
    def test_scan_default_output_is_raw_timeline(self):
        from backend.main import build_parser
        args = build_parser().parse_args(["scan"])
        self.assertEqual(args.output, "data/pending/raw-timeline.jsonl")
