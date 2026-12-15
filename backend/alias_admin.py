"""Apply one alias management operation in a GitHub Actions writer workflow."""
from __future__ import annotations
import argparse, json
from backend.alias_store import add_alias, update_alias, delete_alias, load_aliases

def main(argv=None):
    p=argparse.ArgumentParser(description="Manage human-confirmed song aliases")
    p.add_argument("--data-dir", default="data")
    p.add_argument("--site-data-dir", default="site/data")
    p.add_argument("--action", choices=("add","update","delete","list"), required=True)
    p.add_argument("--source", default="")
    p.add_argument("--old-source", default="")
    p.add_argument("--canonical", default="")
    p.add_argument("--artist", default="")
    a=p.parse_args(argv)
    if a.action == "add":
        changed=add_alias(a.data_dir,a.source,a.canonical,artist=a.artist,reviewed_from="manual_admin",canonical_data_dir=a.site_data_dir)
    elif a.action == "update":
        changed=update_alias(a.data_dir,a.old_source,a.source,a.canonical,artist=a.artist,canonical_data_dir=a.site_data_dir)
    elif a.action == "delete":
        changed=delete_alias(a.data_dir,a.source)
    else:
        print(json.dumps(load_aliases(a.data_dir),ensure_ascii=False)); return 0
    print(json.dumps({"action":a.action,"changed":changed,"count":len(load_aliases(a.data_dir))},ensure_ascii=False))
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
