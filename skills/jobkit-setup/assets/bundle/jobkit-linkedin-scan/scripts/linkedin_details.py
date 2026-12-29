#!/usr/bin/env python3
"""Fetch full descriptions for LinkedIn cards and write an enriched card list.
Usage: linkedin_details.py --cards candidates.json --out detailed.json
Offline: --fixture-dir DIR containing <id>.html files.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import time
from linkedin_scan import get,Blocked

def enrich(c,page):
    c=normalize(c,"linkedin")
    m=re.search(r'<div[^>]*show-more-less-html__markup[^>]*>(.*?)</div>',page,re.S|re.I)
    if m:
        body=re.sub(r"<(?:br|/p|/li|/h\d|ul|ol)[^>]*>","\n",m.group(1),flags=re.I)
        body=html.unescape(re.sub(r"<[^>]+>"," ",body))
        c["description"]="\n".join(clean(x) for x in body.splitlines() if clean(x))
    sal=re.search(r'class="[^"]*compensation__salary[^"]*"[^>]*>(.*?)</div>',page,re.S|re.I)
    if sal:c["salary"]=strip_html(sal.group(1))
    c["criteria"]=[strip_html(x) for x in re.findall(r'class="[^"]*description__job-criteria-text[^"]*"[^>]*>(.*?)</span>',page,re.S|re.I)]
    c["closed"]=bool(re.search(r"No longer accepting applications",page,re.I))
    return c

def main():
    ap=parser(__doc__)
    ap.add_argument("--cards",required=True)
    ap.add_argument("--out",required=True)
    ap.add_argument("--fixture-dir")
    ap.add_argument("--delay",type=float,default=1)
    a=ap.parse_args()
    cards=load(a.cards);out=[];blocked=""
    for c in cards:
        c=normalize(c)
        key=url_key(c["url"])
        if blocked or not key.startswith("linkedin:"):
            out.append(c);continue
        jid=key.split(":",1)[1]
        try:
            if a.fixture_dir:
                p=Path(a.fixture_dir)/(jid+".html")
                page=p.read_text(encoding="utf-8") if p.exists() else ""
            else:
                page=get("https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/"+jid)
            c=enrich(c,page)
        except Blocked as e:
            blocked=str(e)
        out.append(c)
        if not a.fixture_dir and not blocked and a.delay:time.sleep(a.delay)
    save(a.out,out)
    print(f"cards {len(out)} descriptions {sum(bool(c.get('description')) for c in out)} closed {sum(bool(c.get('closed')) for c in out)}")
    if blocked:
        print("BLOCKED: "+blocked+"; remaining cards saved without descriptions")
        return 3
    return 0

if __name__=="__main__":
    sys.exit(main())
