import csv, json, tempfile, unittest
from pathlib import Path
from backend.alias_store import add_alias, update_alias, delete_alias, load_aliases
from backend.review import process_review, record_id
from backend.main import main
from backend.publisher import publish
from backend.data_validator import validate_all

class FinalIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.runtime = self.root / 'data'
        self.public = self.root / 'site' / 'data'
        (self.runtime / 'aliases').mkdir(parents=True)
        (self.runtime / 'cache').mkdir()
        (self.runtime / 'pending').mkdir()
        (self.public / 'songs').mkdir(parents=True)
        (self.public / 'vtubers.csv').write_text('id,name,reading,channel_id,color,note\r\nartist,Artist,,,,\r\n', encoding='utf-8')
        (self.public / 'index.json').write_text('[]\n', encoding='utf-8')
        with (self.public / 'songs' / 'artist.csv').open('w', encoding='utf-8', newline='') as f:
            csv.writer(f, lineterminator='\r\n').writerow(['date','stream_title','title','artist','vtuber','video','start','end','note','verified'])
            csv.writer(f, lineterminator='\r\n').writerow(['2025-01-01','Stream','Known Song','Artist','artist','abcdefghijk','0:01:00','','',''])
        (self.public / 'index.json').write_text(json.dumps(['songs/artist.csv'])+'\n',encoding='utf-8')
        (self.public / 'songs.csv').write_text('date,stream_title,title,artist,vtuber,video,start,end,note,verified\r\n',encoding='utf-8')
        (self.public / 'covers.csv').write_text('date,title,artist,vtuber,video,start,end,note,verified\r\n',encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_alias_requires_existing_canonical(self):
        with self.assertRaisesRegex(ValueError, 'must exactly match'):
            add_alias(self.runtime, 'old name', 'not in csv', canonical_data_dir=self.public)
        self.assertEqual(load_aliases(self.runtime), [])

    def test_alias_add_update_delete_and_cache_invalidation(self):
        cache=self.runtime/'cache'/'standardizer-cache.json'
        cache.write_text('{}',encoding='utf-8')
        self.assertTrue(add_alias(self.runtime,'Old Name','Known Song',artist='Artist',canonical_data_dir=self.public))
        self.assertFalse(cache.exists())
        self.assertEqual(load_aliases(self.runtime)[0]['canonical'],'Known Song')
        self.assertTrue(update_alias(self.runtime,'Old Name','Older Name','Known Song',artist='Artist',canonical_data_dir=self.public))
        self.assertEqual(load_aliases(self.runtime)[0]['source'],'Older Name')
        self.assertTrue(delete_alias(self.runtime,'Older Name'))
        self.assertEqual(load_aliases(self.runtime),[])

    def test_publisher_writes_public_site_data_and_private_pending(self):
        result = {'status':'ready','row':{'date':'2025-01-02','stream_title':'Stream 2','title':'New Song','artist':'Artist','vtuber':'artist','video':'zzzzzzzzzzz','start':'0:02:00'},'channel':{'channel_id':'','name':''}}
        summary=publish([result],data_dir=self.public,pending_dir=self.runtime/'pending')
        self.assertEqual(summary['published'],1)
        self.assertTrue((self.public/'songs'/'artist.csv').read_bytes().endswith(b'\r\n'))
        self.assertFalse((self.public/'pending'/'publish-pending.jsonl').exists())

    def test_validator_checks_original_site_data_contract(self):
        result=validate_all(self.public)
        self.assertTrue(result['ok'])


    def test_review_uses_private_queue_and_public_site_csv_separately(self):
        queue=self.runtime/'pending'/'publish-pending.jsonl'
        record={'status':'pending','row':{'date':'2025-01-03','stream_title':'Stream 3','title':'Rough','artist':'Artist','vtuber':'artist','video':'yyyyyyyyyyy','start':'0:03:00','end':'','note':'','verified':''},'channel':{},'pending':{'raw_content':'03:00 Rough alias','source':{'song_name':'Rough alias','content':'03:00 Rough alias'}}}
        line=json.dumps(record,ensure_ascii=False,sort_keys=True)
        queue.write_text(line+'\n',encoding='utf-8')
        result=process_review(self.runtime,target_id=record_id(line),decision='approve',title='Known Song',artist='Artist',add_to_alias=True,site_data_dir=self.public)
        self.assertEqual(result['outcome'],'approved')
        self.assertTrue(result['alias_added'])
        self.assertEqual(load_aliases(self.runtime)[0]['source'],'Rough alias')
        self.assertFalse(queue.read_text(encoding='utf-8').strip())
        self.assertTrue(any('yyyyyyyyyyy' in row for row in (self.public/'songs'/'artist.csv').read_text(encoding='utf-8').splitlines()))


    def test_alias_change_clears_incremental_processed_checkpoint(self):
        checkpoint=self.runtime/'cache'/'processed_run_ids.json'
        checkpoint.write_text('["old-run"]',encoding='utf-8')
        add_alias(self.runtime,'Old Name','Known Song',canonical_data_dir=self.public)
        self.assertFalse(checkpoint.exists())

    def test_incremental_command_checkpoints_only_after_publish(self):
        raw=self.runtime/'pending'/'raw-timeline.jsonl'
        raw.write_text(json.dumps({'video_id':'zzzzzzzzzzz','timestamp':'00:02','content':'Unmatched New Song','channel_id':'UCunknown','channel_name':'Unknown Singer','video_title':'歌枠','published_jst':'2025-01-02'},ensure_ascii=False)+'\n',encoding='utf-8')
        self.assertEqual(main(['standardize','--root',str(self.root)]),0)
        standardized=self.runtime/'pending'/'standardized-results.jsonl'
        first=standardized.read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(first),1)
        self.assertEqual(main(['publish','--root',str(self.root)]),0)
        checkpoint=json.loads((self.runtime/'cache'/'processed_run_ids.json').read_text(encoding='utf-8'))
        self.assertEqual(len(checkpoint),1)
        self.assertEqual(main(['standardize','--root',str(self.root)]),0)
        self.assertEqual(standardized.read_text(encoding='utf-8').strip(),'')
        pending=(self.runtime/'pending'/'publish-pending.jsonl').read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(pending),1)

    def test_alias_workflow_exists_with_shared_writer_and_allowlist(self):
        wf=(Path(__file__).resolve().parents[1]/'.github/workflows/alias-admin.yml').read_text(encoding='utf-8')
        self.assertIn('uta-archive-data-writer',wf)
        self.assertIn('UTA_ALLOWED_ACTORS',wf)
        self.assertIn('backend.alias_admin',wf)

    def test_admin_alias_management_controls_exist(self):
        root=Path(__file__).resolve().parents[1]
        html=(root/'site/admin/index.html').read_text(encoding='utf-8')
        js=(root/'site/admin/assets/admin.js').read_text(encoding='utf-8')
        self.assertIn('Alias 管理',html)
        self.assertIn('alias-search',html)
        self.assertIn('alias-runs',html)
        self.assertIn('alias-admin.yml',js)
        self.assertIn('update',js)
        self.assertIn('delete',js)

if __name__ == '__main__':
    unittest.main()
