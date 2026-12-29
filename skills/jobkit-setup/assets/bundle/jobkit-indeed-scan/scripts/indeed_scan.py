#!/usr/bin/env python3
"""Build Indeed search URLs or normalize and deduplicate captured Indeed cards.
  indeed_scan.py queries --out RUN/indeed_queries.json
  indeed_scan.py collect --cards captured.json --out RUN/indeed_scan.json
Captured cards: title, company, location, salary, url.
If Indeed blocks automated access, use jobkit-email-alerts instead.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

from urllib.parse import urlencode
from validate_setup import require_ready

def main():
    ap=parser(__doc__)
    ap.add_argument("command",choices=["queries","collect"])
    ap.add_argument("--cards")
    ap.add_argument("--out",required=True)
    ap.add_argument("--days",type=int,default=1)
    a=ap.parse_args()
    root=root_of(a)
    require_ready(root)
    if a.command=="queries":
        queries=[]; seen=set()
        for cat,c in configs(root).items():
            if "indeed" not in c.get("platforms",[]): continue
            places=[]
            if c.get("local_enabled"):
                places += [(x,False) for x in c.get("locations",[])]
            if (c.get("remote") or {}).get("enabled"):
                places += [(x,True) for x in c["remote"].get("allowed_regions",[])]
            for k in c["keywords"]:
                for loc,remote in places:
                    key=(k,loc,remote)
                    if key in seen: continue
                    seen.add(key)
                    q={"q":k+(" remote" if remote else ""),"l":loc,"fromage":a.days}
                    if not remote: q["radius"]=c["radius_miles"]
                    queries.append({"category":cat,"keyword":k,"location":loc,"remote":remote,
                                    "url":"https://www.indeed.com/jobs?"+urlencode(q)})
        save(a.out,queries)
        print(f"queries {len(queries)} -> {a.out}")
        return 0
    if not a.cards: ap.error("collect needs --cards")
    cards=[]; rejected=0
    for raw in load(a.cards):
        c=normalize(raw,"indeed")
        if not re.fullmatch(r"https://www\.indeed\.com/viewjob\?jk=[a-z0-9]{16}",c["url"]):
            rejected+=1
            continue
        c["platform"]="indeed"
        c["id"]=url_key(c["url"])
        cards.append(c)
    fresh=fresh_cards(cards,root,"indeed")
    save(a.out,fresh)
    md=Path(a.out).with_suffix(".md")
    md.write_text("".join(f"- {c['title']} — {c['company']} — {c['location']} — {c['salary'] or 'pay unlisted'} — {c['url']}{chr(10)}" for c in fresh),encoding="utf-8")
    print(f"captured {len(cards)+rejected} invalid {rejected} fresh {len(fresh)} -> {a.out}")
    return 0

if __name__=="__main__":
    sys.exit(main())
