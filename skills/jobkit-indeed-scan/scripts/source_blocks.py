#!/usr/bin/env python3
"""Manage blocked-source backoff.
  source_blocks.py status indeed          exit 0 = may probe, exit 3 = skip this source
  source_blocks.py record indeed blocked
  source_blocks.py record indeed success
Three consecutive blocks pause a source for seven days.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

def probe_allowed(root,source):
    state=load(Path(root)/"source_blocks.json")
    s=state.get(source) or {}
    today=now(root).date().isoformat()
    return not (s.get("skip_until") and today < s["skip_until"])

def record(root,source,result):
    p=Path(root)/"source_blocks.json"
    state=load(p)
    s=state.setdefault(source,{"streak":0,"skip_until":None,"noted":False,"last_403":None})
    today=now(root).date()
    message=""
    if result=="success":
        s.update(streak=0,skip_until=None,noted=False)
    elif result=="blocked":
        s["streak"]=int(s.get("streak") or 0)+1
        s["last_403"]=today.isoformat()
        if s["streak"]>=3 or s.get("skip_until"):
            s["skip_until"]=(today+datetime.timedelta(days=7)).isoformat()
            s["noted"]=True
            message=f"{source} skipped until {s['skip_until']} ({s['streak']} consecutive blocks)"
    else:
        raise SystemExit("result must be blocked or success")
    save(p,state)
    return message

def main():
    ap=parser(__doc__)
    ap.add_argument("command",choices=["status","record"])
    ap.add_argument("source")
    ap.add_argument("result",nargs="?",choices=["success","blocked"])
    a=ap.parse_args()
    root=root_of(a)
    if a.command=="status":
        if probe_allowed(root,a.source):
            print(a.source+": available to probe")
            return 0
        print(a.source+": paused until "+load(root/"source_blocks.json")[a.source]["skip_until"])
        return 3
    if not a.result: ap.error("record needs success or blocked")
    msg=record(root,a.source,a.result)
    print(msg or a.source+": recorded "+a.result)
    return 0

if __name__=="__main__":
    sys.exit(main())
