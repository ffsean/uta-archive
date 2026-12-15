import csv, json, tempfile, unittest
from pathlib import Path
from backend.alias_store import add_alias, build_alias_map, load_aliases, save_aliases
from backend.canonical_store import build_canonical
from backend.standardizer import standardize

class AliasCanonicalTests(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.data=Path(self.tmp.name)/"data"; (self.data/"songs").mkdir(parents=True)
    def tearDown(self): self.tmp.cleanup()
    def test_empty_alias_store_is_empty(self): self.assertEqual(load_aliases(self.data), [])
    def test_add_alias_and_build_map(self):
        self.assertTrue(add_alias(self.data,"歌名（舊表記）","正式歌名",artist="歌手")); self.assertEqual(build_alias_map(self.data),{"歌名（舊表記）":"正式歌名"})
    def test_same_alias_idempotent(self):
        add_alias(self.data,"old","new"); self.assertFalse(add_alias(self.data,"old","new"))
    def test_conflicting_alias_rejected(self):
        add_alias(self.data,"old","new")
        with self.assertRaises(ValueError): add_alias(self.data,"old","other")
    def test_empty_source_rejected(self):
        with self.assertRaises(ValueError): add_alias(self.data," ","new")
    def test_duplicate_normalized_source_rejected(self):
        with self.assertRaises(ValueError): save_aliases(self.data,[{"source":"ABC","canonical":"x"},{"source":"abc","canonical":"y"}])
    def test_bad_schema_rejected(self):
        path=self.data/"aliases"/"aliases.json"; path.parent.mkdir(parents=True); path.write_text('{"aliases":[]}')
        with self.assertRaises(ValueError): load_aliases(self.data)
    def test_canonical_built_from_site_csv(self):
        p=self.data/"songs"/"artist.csv"
        with p.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=["title","artist"]); w.writeheader(); w.writerow({"title":"正式歌名","artist":"歌手"})
        canonical, artists=build_canonical(self.data); self.assertEqual(canonical["正式歌名"],"正式歌名"); self.assertEqual(artists["正式歌名"]["歌手"],1)
    def test_standardizer_uses_alias_before_canonical(self):
        add_alias(self.data,"舊表記","正式歌名")
        result=standardize([{"content":"舊表記"}],canonical_map={"正式歌名":"正式歌名"},alias_map=build_alias_map(self.data))[0]
        self.assertEqual(result["standard_song"],"正式歌名"); self.assertEqual(result["method"],"alias")
    def test_standardizer_alias_precedes_similarity(self):
        add_alias(self.data,"old title","target title")
        result=standardize([{"content":"old title"}],canonical_map={"target title":"target title","old titles":"old titles"},alias_map=build_alias_map(self.data))[0]
        self.assertEqual(result["standard_song"],"target title"); self.assertEqual(result["method"],"alias")

if __name__ == "__main__": unittest.main()
