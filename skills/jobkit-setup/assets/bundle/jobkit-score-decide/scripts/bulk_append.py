#!/usr/bin/env python3
"""Append new decisions to the application log, rechecking duplicates under a lock.
Usage: bulk_append.py --decisions decisions.json [--platform linkedin] [--dry-run]
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import log

def main():
    ap=parser(__doc__)
    ap.add_argument("--decisions",required=True)
    ap.add_argument("--platform",help="platform for cards that do not name one")
    ap.add_argument("--dry-run",action="store_true")
    a=ap.parse_args()
    root=root_of(a)
    ds=load(a.decisions)
    counts={}; new=[]; dropped=0
    with log.locked(root):
        ix=log_index(root)
        for d in ds:
            st=d.get("status")
            if st not in ("to_apply","manual_review","skipped"):
                raise SystemExit(f"Invalid decision status: {st}")
        for d in ds:
            if d.get("already_logged") or ix.seen(d):
                dropped+=1
                continue
            platform=d.get("platform") or a.platform
            if not platform:
                raise SystemExit("A decision has no platform; pass --platform.")
            new.append((platform,d))
            ix.add_card(d)
        for _,d in new:
            url=canonical(d.get("url"))
            if not log.valid_url(url):
                raise SystemExit(f'Invalid URL "{url}": must be an http:// or https:// URL with a host')
        for platform,d in new:
            if not a.dry_run:
                log.write_row(root,[platform,d.get("category"),d.get("title"),d.get("company"),
                    d.get("location"),canonical(d.get("url")),d.get("score"),d.get("status"),d.get("reason")])
            counts[d["status"]]=counts.get(d["status"],0)+1
    print(("would append " if a.dry_run else "appended ")+json.dumps(counts)+f" already_logged {dropped}")
    for _,d in sorted(new,key=lambda x:-float(x[1].get("score") or 0)):
        if d["status"]!="skipped":
            print(d["score"],d["status"],d["url"],d["reason"])

if __name__=="__main__":
    main()
