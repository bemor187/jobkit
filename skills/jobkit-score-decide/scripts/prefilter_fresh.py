#!/usr/bin/env python3
"""Drop cards already in the application log and duplicates within the input.
Usage: prefilter_fresh.py --cards a.json [b.json ...] --out fresh.json
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

def main():
    ap=parser(__doc__)
    ap.add_argument("--cards",nargs="+",required=True)
    ap.add_argument("--out",required=True)
    ap.add_argument("--platform",default="")
    a=ap.parse_args()
    root=root_of(a)
    cards=[]
    for p in a.cards:
        data=load(p)
        if not isinstance(data,list):
            raise SystemExit(f"{p} must contain a JSON list")
        cards.extend(data)
    fresh=fresh_cards(cards,root,a.platform)
    save(a.out,fresh)
    print(f"total {len(cards)} fresh {len(fresh)} dropped {len(cards)-len(fresh)} -> {a.out}")

if __name__=="__main__":
    main()
