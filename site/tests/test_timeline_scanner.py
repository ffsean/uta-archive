import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from backend.timeline_scanner import (
    _jst_date, fetch_comments, fetch_description_setlist,
    load_scan_state, save_scan_state, scan_targets,
)

class FakeRequest:
    def __init__(self, response=None, error=None): self.response=response; self.error=error
    def execute(self):
        if self.error: raise self.error
        return self.response

class FakeResource:
    def __init__(self, responses): self.responses=list(responses); self.calls=[]
    def list(self, **kwargs):
        self.calls.append(kwargs)
        item=self.responses.pop(0)
        return item if isinstance(item, FakeRequest) else FakeRequest(response=item)

class FakeClient:
    def __init__(self):
        self.service=object()
        self.comment_resource=FakeResource([])
        self.video_resource=FakeResource([])
        self.playlist_videos=[]
    def call_api(self, func, **kwargs): return func(**kwargs).execute()
    def rotate_key(self): self.service=None; return False
    def scan_playlist(self, playlist_id, processed): self.last_processed=set(processed); return self.playlist_videos
    def scan_channel(self, channel_id, processed): self.last_processed=set(processed); return self.playlist_videos

class TimelineScannerTests(unittest.TestCase):
    def test_jst_date_conversion(self):
        self.assertEqual(_jst_date('2024-01-01T16:30:00Z'), '2024-01-02')
    def test_invalid_date_blank(self): self.assertEqual(_jst_date('bad'), '')

    def test_fetch_comments_all_pages_and_dedupe(self):
        c=FakeClient()
        text='00:01 First\n00:02 Second\n00:03 Third'
        c.comment_resource.responses=[
            {'items':[{'snippet':{'topLevelComment':{'snippet':{'textDisplay':text,'authorDisplayName':'A'}}}}], 'nextPageToken':'next'},
            {'items':[{'snippet':{'topLevelComment':{'snippet':{'textDisplay':text,'authorDisplayName':'B'}}}}]},
        ]
        c.service=Mock(commentThreads=Mock(return_value=c.comment_resource))
        rows, complete, source=fetch_comments(c,'abcdefghijk')
        self.assertTrue(complete); self.assertEqual(source,'comments'); self.assertEqual(len(rows),3)
        self.assertEqual(c.comment_resource.calls[1]['pageToken'],'next')

    def test_comment_requires_three_timestamps(self):
        c=FakeClient(); c.comment_resource.responses=[{'items':[{'snippet':{'topLevelComment':{'snippet':{'textDisplay':'00:01 only','authorDisplayName':'A'}}}}]}]
        c.service=Mock(commentThreads=Mock(return_value=c.comment_resource))
        rows, complete, _=fetch_comments(c,'abcdefghijk')
        self.assertTrue(complete); self.assertEqual(rows,[])

    def test_description_fallback_parses_setlist(self):
        c=FakeClient(); c.video_resource.responses=[{'items':[{'snippet':{'description':'Setlist:\n01:23 Song A\n02:34 Song B'}}]}]
        c.service=Mock(videos=Mock(return_value=c.video_resource))
        rows, complete=fetch_description_setlist(c,'abcdefghijk')
        self.assertTrue(complete); self.assertEqual(len(rows),2)

    def test_description_missing_setlist_empty(self):
        c=FakeClient(); c.video_resource.responses=[{'items':[{'snippet':{'description':'No setlist here'}}]}]
        c.service=Mock(videos=Mock(return_value=c.video_resource))
        rows, complete=fetch_description_setlist(c,'abcdefghijk')
        self.assertTrue(complete); self.assertEqual(rows,[])

    def test_state_default_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json'; state=load_scan_state(p)
            self.assertEqual(state,{'completed_videos':{},'completed_targets':{}})
            state['completed_videos']['abcdefghijk']={'status':'done'}; save_scan_state(p,state)
            self.assertEqual(load_scan_state(p)['completed_videos']['abcdefghijk']['status'],'done')

    def test_scan_writes_comment_rows_and_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            c=FakeClient(); c.playlist_videos=[{'video_id':'abcdefghijk','video_title':'歌枠 karaoke','published_at':'2024-01-01T00:00:00Z'}]
            c.comment_resource.responses=[{'items':[{'snippet':{'topLevelComment':{'snippet':{'textDisplay':'00:01 Song A\n00:02 Song B\n00:03 Song C','authorDisplayName':'user'}}}}]}]
            c.service=Mock(commentThreads=Mock(return_value=c.comment_resource))
            state=Path(d)/'state.json'; output=Path(d)/'raw.jsonl'
            result=scan_targets(c,[{'channel_id':'UC123','name':'Test'}],set(),state_path=state,output_path=output)
            self.assertEqual(result['raw_records_added'],3)
            rows=[json.loads(x) for x in output.read_text().splitlines()]
            self.assertEqual(rows[0]['published_jst'],'2024-01-01')
            self.assertEqual(load_scan_state(state)['completed_videos']['abcdefghijk']['status'],'completed_with_records')

    def test_playlist_scan_uses_video_owner_channel_for_publishing(self):
        with tempfile.TemporaryDirectory() as d:
            c=FakeClient(); c.playlist_videos=[{'video_id':'abcdefghijk','video_title':'Playlist song','published_at':'2024-01-01T00:00:00Z','channel_id':'UCowner','channel_name':'Actual Singer'}]
            c.comment_resource.responses=[{'items':[{'snippet':{'topLevelComment':{'snippet':{'textDisplay':'00:01 Song A\n00:02 Song B\n00:03 Song C','authorDisplayName':'user'}}}}]}]
            c.service=Mock(commentThreads=Mock(return_value=c.comment_resource))
            output=Path(d)/'raw.jsonl'
            scan_targets(c,[{'playlist_id':'PL123','name':'Playlist'}],set(),state_path=Path(d)/'s.json',output_path=output)
            row=json.loads(output.read_text().splitlines()[0])
            self.assertEqual(row['channel_id'],'UCowner')
            self.assertEqual(row['channel_name'],'Actual Singer')

    def test_non_singing_channel_title_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            c=FakeClient(); c.playlist_videos=[{'video_id':'abcdefghijk','video_title':'雑談配信','published_at':'2024-01-01T00:00:00Z'}]
            result=scan_targets(c,[{'channel_id':'UC123','name':'Test'}],set(),state_path=Path(d)/'s.json',output_path=Path(d)/'o.jsonl')
            self.assertEqual(result['completed_videos'],1); self.assertFalse(Path(d,'o.jsonl').exists())

    def test_processed_video_skipped_by_scanner(self):
        with tempfile.TemporaryDirectory() as d:
            c=FakeClient(); c.playlist_videos=[{'video_id':'abcdefghijk','video_title':'歌枠','published_at':''}]
            result=scan_targets(c,[{'playlist_id':'PL123','name':'Test'}],{'abcdefghijk'},state_path=Path(d)/'s.json',output_path=Path(d)/'o.jsonl')
            self.assertEqual(result['discovered_videos'],0)

    def test_checkpointed_empty_video_is_passed_as_safe_stop(self):
        with tempfile.TemporaryDirectory() as d:
            c=FakeClient(); c.playlist_videos=[]
            state=Path(d)/'s.json'; save_scan_state(state, {'completed_videos':{'abcdefghijk':{'status':'completed_no_timeline'}},'completed_targets':{}})
            scan_targets(c,[{'playlist_id':'PL123','name':'Test'}],set(),state_path=state,output_path=Path(d)/'o.jsonl')
            # Fake client records the IDs supplied by scan_targets.
            self.assertIn('abcdefghijk', c.last_processed)

    def test_existing_jsonl_deduplicates_on_rerun_output(self):
        with tempfile.TemporaryDirectory() as d:
            c=FakeClient(); c.playlist_videos=[{'video_id':'abcdefghijk','video_title':'歌枠','published_at':''}]
            c.comment_resource.responses=[{'items':[{'snippet':{'topLevelComment':{'snippet':{'textDisplay':'00:01 A\n00:02 B\n00:03 C','authorDisplayName':'u'}}}}]}]
            c.service=Mock(commentThreads=Mock(return_value=c.comment_resource))
            out=Path(d)/'raw.jsonl'; out.write_text(json.dumps({'video_id':'abcdefghijk','timestamp':'00:01','content':'A'})+'\n')
            scan_targets(c,[{'playlist_id':'PL1','name':'P'}],set(),state_path=Path(d)/'s.json',output_path=out)
            rows=[json.loads(x) for x in out.read_text().splitlines()]
            self.assertEqual(len(rows),3)

    def test_quota_exhaustion_does_not_checkpoint_video(self):
        with tempfile.TemporaryDirectory() as d:
            c=FakeClient(); c.playlist_videos=[{'video_id':'abcdefghijk','video_title':'歌枠','published_at':''}]
            c.comment_resource.responses=[FakeRequest(error=Exception('quotaExceeded'))]
            c.service=Mock(commentThreads=Mock(return_value=c.comment_resource))
            state=Path(d)/'s.json'
            result=scan_targets(c,[{'playlist_id':'PL1','name':'P'}],set(),state_path=state,output_path=Path(d)/'o.jsonl')
            self.assertTrue(result['paused_for_quota'])
            self.assertNotIn('abcdefghijk',load_scan_state(state)['completed_videos'])

    def test_completed_empty_video_is_checkpointed(self):
        with tempfile.TemporaryDirectory() as d:
            c=FakeClient(); c.playlist_videos=[{'video_id':'abcdefghijk','video_title':'歌枠','published_at':''}]
            c.comment_resource.responses=[{'items':[]}]
            c.video_resource.responses=[{'items':[{'snippet':{'description':'empty'}}]}]
            c.service=Mock(commentThreads=Mock(return_value=c.comment_resource),videos=Mock(return_value=c.video_resource))
            state=Path(d)/'s.json'
            scan_targets(c,[{'playlist_id':'PL1','name':'P'}],set(),state_path=state,output_path=Path(d)/'o.jsonl')
            self.assertEqual(load_scan_state(state)['completed_videos']['abcdefghijk']['status'],'completed_no_timeline')

if __name__=='__main__': unittest.main()
