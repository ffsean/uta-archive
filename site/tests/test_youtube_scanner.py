import unittest
from unittest.mock import Mock

from backend.youtube_scanner import (
    YouTubeScanner, extract_playlist_id, get_upload_playlist_id,
    is_valid_singing_title, parse_playlist_input,
)


class Request:
    def __init__(self, result=None, error=None):
        self.result, self.error = result, error
    def execute(self):
        if self.error:
            raise self.error
        return self.result


class Resource:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls = []
    def list(self, **kwargs):
        self.calls.append(kwargs)
        return Request(self.pages.pop(0) if self.pages else None)


class Service:
    def __init__(self, pages):
        self.resource = Resource(pages)
    def playlistItems(self):
        return self.resource


class ScannerTests(unittest.TestCase):
    def test_upload_playlist_id(self):
        self.assertEqual(get_upload_playlist_id('UCabcdef'), 'UUabcdef')
        self.assertEqual(get_upload_playlist_id('PLabcdef'), 'PLabcdef')

    def test_extract_playlist_id(self):
        self.assertEqual(extract_playlist_id('https://youtube.com/playlist?list=PLabc_1'), 'PLabc_1')
        self.assertEqual(extract_playlist_id('PLabc'), 'PLabc')

    def test_parse_playlist_flags(self):
        self.assertEqual(parse_playlist_input('PLabc,ALL'), ('PLabc', 'all'))
        self.assertEqual(parse_playlist_input('PLabc,check'), ('PLabc', 'check'))
        self.assertEqual(parse_playlist_input('PLabc,other'), ('PLabc,other', None))

    def test_singing_title_filter(self):
        self.assertTrue(is_valid_singing_title('【歌枠】夜の歌回'))
        self.assertTrue(is_valid_singing_title('Karaoke stream'))
        self.assertFalse(is_valid_singing_title('雑談とゲーム'))

    def test_scan_playlist_collects_pages(self):
        pages = [
            {'items': [{'contentDetails': {'videoId': 'v1', 'videoPublishedAt': '2026-01-01'}, 'snippet': {'title': '歌枠', 'publishedAt': 'fallback', 'channelId': 'UCchannel1', 'channelTitle': 'Singer'}}], 'nextPageToken': 'next'},
            {'items': [{'contentDetails': {'videoId': 'v2'}, 'snippet': {'title': '雑談', 'publishedAt': '2026-01-02'}}]},
        ]
        service = Service(pages)
        scanner = YouTubeScanner(['key'], lambda _: service)
        result = scanner.scan_playlist('PLabc')
        self.assertEqual([v['video_id'] for v in result], ['v1', 'v2'])
        self.assertEqual(result[0]['published_at'], '2026-01-01')
        self.assertEqual(result[0]['channel_id'], 'UCchannel1')
        self.assertEqual(result[0]['channel_name'], 'Singer')
        self.assertEqual(service.resource.calls[1]['pageToken'], 'next')

    def test_safe_stop_at_processed_video(self):
        service = Service([{'items': [
            {'contentDetails': {'videoId': 'new'}, 'snippet': {'title': 'new', 'publishedAt': 'date'}},
            {'contentDetails': {'videoId': 'old'}, 'snippet': {'title': 'old', 'publishedAt': 'date'}},
            {'contentDetails': {'videoId': 'later'}, 'snippet': {'title': 'later', 'publishedAt': 'date'}},
        ], 'nextPageToken': 'must-not-fetch'}])
        scanner = YouTubeScanner(['key'], lambda _: service)
        result = scanner.scan_playlist('PLabc', {'old'})
        self.assertEqual([v['video_id'] for v in result], ['new'])
        self.assertEqual(len(service.resource.calls), 1)

    def test_channel_uses_uploads_playlist(self):
        service = Service([{'items': []}])
        scanner = YouTubeScanner(['key'], lambda _: service)
        scanner.scan_channel('UCxyz')
        self.assertEqual(service.resource.calls[0]['playlistId'], 'UUxyz')

    def test_no_keys_returns_empty_scan(self):
        scanner = YouTubeScanner([], lambda _: self.fail('factory should not run'))
        self.assertEqual(scanner.scan_playlist('PLabc'), [])
        self.assertIsNone(scanner.call_api(lambda **_: None))

    def test_quota_rotates_to_next_key(self):
        services = [Mock(), Mock()]
        scanner = YouTubeScanner(['k1', 'k2'], lambda key: services[0] if key == 'k1' else services[1])
        calls = []
        def request(**kwargs):
            calls.append(scanner.key_index)
            if len(calls) == 1:
                raise RuntimeError('HttpError 403 quotaExceeded')
            return Request({'ok': True})
        self.assertEqual(scanner.call_api(request), {'ok': True})
        self.assertEqual(calls, [0, 1])
        self.assertEqual(scanner.key_index, 1)

    def test_non_quota_error_propagates(self):
        scanner = YouTubeScanner(['k1'], lambda _: object())
        with self.assertRaisesRegex(RuntimeError, 'invalid request'):
            scanner.call_api(lambda **_: Request(error=RuntimeError('invalid request')))


if __name__ == '__main__':
    unittest.main()
