import unittest, tempfile, json
from pathlib import Path
from backend.standardizer import (clean_song,clean_artist,normalize_content,normalize_for_comparison,split_song_artist_v8,parse_song_full,SongStandardizer,standardize,build_dictionaries,save_cache,load_cache)

class CleaningTests(unittest.TestCase):
 def test_prefix_and_timestamp(self): self.assertEqual(normalize_content("03:20 1. 🎤 夜に駆ける"),"夜に駆ける")
 def test_song_cleaning(self): self.assertEqual(clean_song("🎵 夜に駆ける ✨"),"夜に駆ける")
 def test_artist_year(self): self.assertEqual(clean_artist("YOASOBI (2020)"),"YOASOBI")
 def test_compare_normalizes_spaces_and_brackets(self): self.assertEqual(normalize_for_comparison("ＡＢＣ (Live)"),"ａｂｃlive")
 def test_slash_split(self): self.assertEqual(split_song_artist_v8("夜に駆ける / YOASOBI"),("夜に駆ける","YOASOBI"))
 def test_dash_split(self): self.assertEqual(split_song_artist_v8("怪物 - YOASOBI"),("怪物","YOASOBI"))
 def test_parenthesis_split(self): self.assertEqual(split_song_artist_v8("夜に駆ける (YOASOBI)"),("夜に駆ける","YOASOBI"))
 def test_parse_timestamp_only_rejected(self): self.assertEqual(parse_song_full("03:20"),("",""))
 def test_special_skip(self): self.assertEqual(parse_song_full("- 雑談"),("",""))

class MatchingTests(unittest.TestCase):
 def test_alias_precedes_canonical(self):
  r=SongStandardizer({'canonical':'Canonical'},{'alias':'Canonical'}).process_one('alias'); self.assertEqual(r['method'],'alias')
 def test_exact_canonical(self):
  r=SongStandardizer({'夜に駆ける':'夜に駆ける'}).process_one('夜に駆ける'); self.assertEqual(r['method'],'exact')
 def test_similarity_90(self):
  r=SongStandardizer({'abcdefghij':'abcdefghij'},similarity_threshold=90).process_one('abcdefghik'); self.assertEqual(r['method'],'similarity')
 def test_low_similarity_skipped(self):
  r=SongStandardizer({'abcdef':'abcdef'}).process_one('xyz'); self.assertEqual(r['output_type'],'skipped')
 def test_cache_reused(self):
  e=SongStandardizer(cache={'Song':{'song_name':'Song','artist_name':'','standard_song':'Song','standard_artist':'','method':'exact','confidence':1,'output_type':'processed'}}); self.assertEqual(e.process_one('Song')['method'],'exact'); self.assertEqual(e.stats['cache'],1)
 def test_protected_song(self):
  r=SongStandardizer(protected_songs={'Song'}).process_one('Song'); self.assertEqual(r['song_name'],'Song')
 def test_artist_reference(self):
  c,a=build_dictionaries([{'title':'Song','artist':'Artist'},{'title':'Song','artist':'Artist'}]); self.assertEqual(a['song']['Artist'],2)
 def test_incremental_skips_run_id(self):
  r=standardize([{'content':'Song','run_id':'r1'},{'content':'Other','run_id':'r2'}],processed_run_ids={'r1'}); self.assertEqual(len(r),1); self.assertEqual(r[0]['run_id'],'r2')
 def test_review_mode_only_review(self):
  rows=standardize([{'content':'abcdeg'},{'content':'unrelated'}],mode='review',canonical_map={'abcdef':'abcdef'}); self.assertTrue(all(x['output_type']=='review' for x in rows))
 def test_invalid_mode(self):
  with self.assertRaises(ValueError): standardize([],mode='full')
 def test_cache_roundtrip(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'cache.json'; save_cache({'a':{'x':1}},p); self.assertEqual(load_cache(p),{'a':{'x':1}})

if __name__=='__main__': unittest.main()
