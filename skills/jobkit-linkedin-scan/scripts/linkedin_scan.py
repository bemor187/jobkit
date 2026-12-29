#!/usr/bin/env python3
"""Search LinkedIn public guest listings using active category configs.
Exit 3 means blocked or rate-limited; partial results are saved and the same command resumes.
Use --fixture FILE with {"html": "..."} or {"pages": [...]} for an offline test.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import time, urllib.request, urllib.error
from urllib.parse import urlencode
from validate_setup import require_ready

class Blocked(Exception):
    pass

def get(url):
    for wait in (0,30,90):
        if wait:
            print(f"rate limited; backing off {wait}s",flush=True)
            time.sleep(wait)
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; personal-job-search/1.0)"})
        try:
            with urllib.request.urlopen(req,timeout=25) as r:
                return r.read().decode("utf-8",errors="replace")
        except urllib.error.HTTPError as e:
            if e.code==429: continue
            if e.code in (401,403,999): raise Blocked(f"HTTP {e.code}")
            raise
        except (urllib.error.URLError,TimeoutError) as e:
            raise Blocked(str(e))
    raise Blocked("HTTP 429")

def parse(page,keyword="",query="",category=""):
    out=[]
    # Split before each list item; keep only chunks containing a job posting.
    for card in re.split(r"<li\b[^>]*>",page,flags=re.I)[1:]:
        m=re.search(r"jobPosting:(\d+)",card) or re.search(r"/jobs/view/(?:[^\"'?]*?-)?(\d+)(?:[/?\"'])",card)
        if not m: continue
        def g(pattern):
            x=re.search(pattern,card,re.S|re.I)
            return strip_html(x.group(1)) if x else ""
        jid=m.group(1)
        c=normalize({
            "id":jid,
            "title":g(r'class="[^"]*base-search-card__title[^"]*"[^>]*>(.*?)</h3>'),
            "company":g(r'class="[^"]*base-search-card__subtitle[^"]*"[^>]*>(.*?)</h4>'),
            "location":g(r'class="[^"]*job-search-card__location[^"]*"[^>]*>(.*?)</span>'),
            "salary":g(r'class="[^"]*job-search-card__salary-info[^"]*"[^>]*>(.*?)</span>'),
            "url":"https://www.linkedin.com/jobs/view/"+jid,
            "kw":keyword,"q":query,"category":category,"platform":"linkedin"
        })
        if query and c.get("_remote_query"): pass
        out.append(c)
    return out

def queries(cfgs):
    out=[];seen=set()
    for cat,c in cfgs.items():
        if "linkedin" not in c.get("platforms",[]): continue
        places=[]
        if c.get("local_enabled"):
            places += [(loc,c.get("radius_miles")) for loc in c["locations"]]
        if c.get("remote",{}).get("enabled"):
            places += [(loc,"remote") for loc in c["remote"]["allowed_regions"]]
        for k in c["keywords"]:
            for loc,d in places:
                win=c.get("linkedin_window","r86400")
                key=f"{k}|{loc}|{d}|{win}"
                if key in seen: continue
                seen.add(key)
                out.append((key,k,loc,d,win,cat))
    return out

def main():
    ap=parser(__doc__)
    ap.add_argument("--out",required=True,help="run directory")
    ap.add_argument("--prev",help="previous li.json; defaults to no previous-run exclusion")
    ap.add_argument("--fixture",help="offline JSON fixture containing pages of LinkedIn HTML")
    ap.add_argument("--delay",type=float,default=1.0)
    a=ap.parse_args()
    root=root_of(a);require_ready(root)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    sp=out/"scan_state.json"
    st=load(sp,{"done":[],"seen":{}})
    seen=st["seen"];qs=queries(configs(root))
    blocked="";empty=0
    fixture=load(a.fixture) if a.fixture else None
    for qi,(key,k,loc,d,win,cat) in enumerate(qs):
        if key in st["done"]: continue
        p={"keywords":k,"location":loc,"f_TPR":win,"start":0}
        if d=="remote":p["f_WT"]=2
        elif d is not None:p["distance"]=d
        url="https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?"+urlencode(p)
        try:
            if fixture is not None:
                pages=fixture.get("pages",[fixture.get("html","")])
                page=pages[qi] if qi<len(pages) else ""
            else:
                page=get(url)
        except (Blocked,urllib.error.HTTPError) as e:
            blocked=str(e)
            break
        cards=parse(page,k,loc,cat)
        if not cards: empty+=1
        for c in cards:
            if d=="remote":
                # Preserve the actual location text; record the search context separately.
                c["searched_as_remote"]=True
            seen.setdefault(c["id"],c)
        st["done"].append(key)
        save(sp,st)
        if fixture is None and a.delay: time.sleep(a.delay)
    prev=set()
    if a.prev and Path(a.prev).exists():
        prev={str(j["id"]) for j in load(a.prev)}
    new=fresh_cards([j for j in seen.values() if str(j["id"]) not in prev],root,"linkedin")
    save(out/"li.json",list(seen.values()))
    save(out/"new.json",new)
    if blocked:
        print(f"BLOCKED ({blocked}) after {len(st['done'])}/{len(qs)} queries; progress saved, rerun the same command later to resume")
    elif sp.exists():
        sp.unlink()
    print(f"total={len(seen)} new={len(new)} empty_queries={empty} queries_done={len(st['done'])}/{len(qs)}")
    return 3 if blocked else 0

if __name__=="__main__":
    sys.exit(main())
