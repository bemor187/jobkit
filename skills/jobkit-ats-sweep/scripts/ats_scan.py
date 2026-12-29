#!/usr/bin/env python3
"""Read public company career boards and open job boards without signing in.
Usage: ats_scan.py RUN_DIR [--all] [--no-open-boards] [--fixture FILE]
       ats_scan.py RUN_DIR --refresh-boards
--all probes both live and candidate boards. --refresh-boards updates boards.json
from a previous run's source_status.json; boards absent from that run are retained.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import ssl, urllib.request, urllib.error, xml.etree.ElementTree as ET
from urllib.parse import urlencode, quote
from concurrent.futures import ThreadPoolExecutor
from validate_setup import require_ready
import skill_crossover as sx
from rules import evaluate

FIXTURE=None
CONNECTORS=("greenhouse","lever","ashby","smartrecruiters","workday")
OPEN=("remoteok","remotive","jobicy","arbeitnow","himalayas","weworkremotely")

class FetchError(Exception):
    def __init__(self,code,note):
        self.code=code;self.note=note
        super().__init__(f"{code}: {note}")

def get(url,data=None):
    if FIXTURE is not None:
        if url not in FIXTURE: raise FetchError(404,"not in offline fixture")
        v=FIXTURE[url]
        if isinstance(v,dict) and "_http_error" in v:
            raise FetchError(v["_http_error"],"fixture error")
        return v.encode() if isinstance(v,str) else json.dumps(v).encode()
    headers={"User-Agent":"personal-job-search/1.0","Accept":"application/json, text/html, application/rss+xml, */*"}
    body=None
    if data is not None:
        body=json.dumps(data).encode();headers["Content-Type"]="application/json"
    req=urllib.request.Request(url,data=body,headers=headers)
    try:
        with urllib.request.urlopen(req,timeout=25,context=ssl.create_default_context()) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise FetchError(e.code,str(e.reason))
    except Exception as e:
        raise FetchError(0,str(e))

def js(url,data=None):
    return json.loads(get(url,data))

def job(title,company,location,url,salary="",description="",remote=False,workplace="",employment=""):
    return dict(title=title or "",company=company or "",location=location or "",url=url or "",
                salary=salary or "",description=strip_description(description),remote=bool(remote),
                workplace_type=workplace or "",employment_type=employment or "")

def strip_description(s):
    s=html.unescape(str(s or ""))
    s=re.sub(r"<(?:br|/p|/li|/div|/h\d)[^>]*>","\n",s,flags=re.I)
    s=re.sub(r"<[^>]+>"," ",s)
    return chr(10).join(clean(x) for x in s.splitlines() if clean(x))

def money(lo,hi,cur,period):
    if not lo and not hi:return ""
    vals=[str(int(x)) if isinstance(x,(int,float)) and float(x).is_integer() else str(x) for x in (lo,hi) if x]
    if len(vals)==2 and vals[0]==vals[1]:vals=vals[:1]
    return (str(cur)+" " if cur else "")+" - ".join(vals)+(" per "+str(period) if period else "")

def company_board(kind,b):
    q=lambda x:quote(str(x),safe="")
    out=[]
    if kind=="greenhouse":
        data=js(f"https://boards-api.greenhouse.io/v1/boards/{q(b)}/jobs?content=true")
        for j in data.get("jobs") or []:
            loc=j.get("location") or {}
            out.append(job(j.get("title"),j.get("company_name") or b,loc.get("name","") if isinstance(loc,dict) else loc,
                           j.get("absolute_url"),description=j.get("content")))
    elif kind=="lever":
        data=js(f"https://api.lever.co/v0/postings/{q(b)}?mode=json")
        for j in data:
            cats=j.get("categories") or {}
            sr=j.get("salaryRange") or {}
            sal=money(sr.get("min"),sr.get("max"),sr.get("currency"),{
                "per-year-salary":"year","per-month-salary":"month","per-hour-wage":"hour"}.get(sr.get("interval"),sr.get("interval")))
            locs=cats.get("allLocations") or []
            loc="; ".join(locs) if locs else cats.get("location","")
            desc=chr(10).join([j.get("descriptionPlain") or strip_description(j.get("description"))]+
                           [strip_description(x.get("text","")+ chr(10)+x.get("content","")) for x in (j.get("lists") or [])]+
                           [j.get("additionalPlain") or ""])
            out.append(job(j.get("text"),b,loc,j.get("hostedUrl") or j.get("applyUrl"),sal,desc,
                           workplace=j.get("workplaceType"),employment=cats.get("commitment")))
    elif kind=="ashby":
        data=js(f"https://api.ashbyhq.com/posting-api/job-board/{q(b)}?includeCompensation=true")
        for j in data.get("jobs") or []:
            if j.get("isListed") is False:continue
            comp=j.get("compensation") or {}
            out.append(job(j.get("title"),b,j.get("location"),j.get("jobUrl") or j.get("applyUrl"),
                           comp.get("scrapeableCompensationSalarySummary") or "",
                           j.get("descriptionPlain") or j.get("descriptionHtml"),
                           remote=j.get("isRemote"),workplace=j.get("workplaceType"),employment=j.get("employmentType")))
    elif kind=="smartrecruiters":
        offset=0
        while True:
            data=js(f"https://api.smartrecruiters.com/v1/companies/{q(b)}/postings?limit=100&offset={offset}")
            items=data.get("content") or []
            for j in items:
                l=j.get("location") or {}
                loc=", ".join(str(x) for x in [l.get("city"),l.get("region"),l.get("country")] if x)
                comp=j.get("company") or {}
                name=comp.get("name",b) if isinstance(comp,dict) else comp
                out.append(job(j.get("name"),name,loc,f"https://jobs.smartrecruiters.com/{q(b)}/{q(j.get('id',''))}",
                               remote=l.get("remote"),workplace="hybrid" if l.get("hybrid") else ""))
            offset+=len(items)
            if not items or offset>=int(data.get("totalFound") or 0) or offset>=500:break
    elif kind=="workday":
        host,tenant,site=b
        if not re.fullmatch(r"[A-Za-z0-9.-]+",host):raise ValueError("invalid Workday host")
        url=f"https://{host}/wday/cxs/{q(tenant)}/{q(site)}/jobs"
        offset=0
        while offset<200:
            data=js(url,{"appliedFacets":{},"limit":20,"offset":offset,"searchText":""})
            items=data.get("jobPostings") or []
            for j in items:
                path=j.get("externalPath") or ""
                link=f"https://{host}/{q(site)}{path}" if path.startswith("/") else ""
                out.append(job(j.get("title"),tenant,j.get("locationsText"),link))
            offset+=len(items)
            if not items or offset>=int(data.get("total") or 0):break
    return out

def open_board(kind,feeds):
    out=[]
    if kind=="remoteok":
        for j in js("https://remoteok.com/api"):
            if isinstance(j,dict) and j.get("position"):
                out.append(job(j.get("position"),j.get("company"),j.get("location") or "Remote",j.get("url") or j.get("apply_url"),
                               money(j.get("salary_min"),j.get("salary_max"),"USD","year"),j.get("description"),remote=True))
    elif kind=="remotive":
        for j in js("https://remotive.com/api/remote-jobs").get("jobs") or []:
            out.append(job(j.get("title"),j.get("company_name"),j.get("candidate_required_location") or "Remote",j.get("url"),
                           j.get("salary"),j.get("description"),remote=True))
    elif kind=="jobicy":
        for j in js("https://jobicy.com/api/v2/remote-jobs?count=50").get("jobs") or []:
            out.append(job(j.get("jobTitle"),j.get("companyName"),j.get("jobGeo") or "Remote",j.get("url"),
                           money(j.get("salaryMin",j.get("annualSalaryMin")),j.get("salaryMax",j.get("annualSalaryMax")),
                               j.get("salaryCurrency","USD"),j.get("salaryPeriod","year")),
                           j.get("jobDescription"),remote=True))
    return out

def open_board_rest(kind,feeds):
    out=[]
    if kind=="arbeitnow":
        for j in js("https://www.arbeitnow.com/api/job-board-api").get("data") or []:
            out.append(job(j.get("title"),j.get("company_name"),j.get("location"),j.get("url"),description=j.get("description"),remote=j.get("remote")))
    elif kind=="himalayas":
        data=js("https://himalayas.app/jobs/api")
        items=data if isinstance(data,list) else (data.get("jobs") or data.get("data") or [])
        for j in items:
            loc=j.get("locationRestrictions") or j.get("location") or "Remote"
            if isinstance(loc,list):loc=", ".join(str(x) for x in loc)
            out.append(job(j.get("title"),j.get("companyName"),loc,j.get("applicationLink") or j.get("url"),
                           description=j.get("description") or j.get("excerpt"),remote=True))
    elif kind=="weworkremotely":
        errors=[]
        for f in feeds:
            try:
                root=ET.fromstring(get(f))
            except Exception as e:
                errors.append(e);continue
            for it in root.findall(".//item"):
                title=it.findtext("title") or ""
                company,role=title.split(":",1) if ":" in title else ("",title)
                out.append(job(role.strip(),company.strip(),it.findtext("region") or "Remote",it.findtext("link"),
                               description=it.findtext("description"),remote=True))
        if errors and not out:raise errors[0]
    return out

def unique(items):
    out=[];seen=set()
    for x in items:
        k=json.dumps(x,sort_keys=True)
        if k not in seen:seen.add(k);out.append(x)
    return out

def refresh(root,run):
    p=root/"boards.json";b=load(p)
    statuses=load(run/"source_status.json")
    for s in statuses:
        kind=s.get("source")
        if kind not in CONNECTORS:continue
        board=s.get("board")
        live=[x for x in b["live"].get(kind,[]) if x!=board]
        cand=[x for x in b.get("candidates",{}).get(kind,[]) if x!=board]
        b.setdefault("candidates",{})
        if s.get("http")==200 and s.get("n",0)>0:
            live.append(board)
        else:
            cand.append(board)
        b["live"][kind]=live
        b["candidates"][kind]=cand
    save(p,b)
    print("updated "+str(p))

def crossover_keep(c,cfgs,answers,skills):
    """Keep an off-keyword ATS card for the crossover check unless a hard rule already rejects it."""
    title=c.get("title") or ""
    pref=answers.get("preferences") or {}
    if first(title,list(pref.get("excluded_job_terms") or [])):
        return False
    if first(c.get("company") or "",list(pref.get("excluded_companies") or [])):
        return False
    for cf in cfgs.values():
        if first(title,cf.get("exclude_keywords")) or first(c.get("company") or "",cf.get("excluded_companies")):
            return False
    cat,cfg=choose_config(c,cfgs)
    action,_,_=evaluate(c,cfg,answers)
    if action=="skip":
        return False
    return sx.crossover(c,cfg,cfgs,skills)["status"] in ("crossover","pending")

def main():
    global FIXTURE
    ap=parser(__doc__)
    ap.add_argument("run_dir")
    ap.add_argument("--all",action="store_true")
    ap.add_argument("--no-open-boards",action="store_true")
    ap.add_argument("--fixture")
    ap.add_argument("--refresh-boards",action="store_true")
    a=ap.parse_args()
    root=root_of(a);run=Path(a.run_dir)
    if a.refresh_boards:
        refresh(root,run);return 0
    require_ready(root)
    if a.fixture:FIXTURE=load(a.fixture)
    cfgs=configs(root)
    answers=load(root/"standard_answers.json",{})
    skills=sx.verified_skills(root,answers)
    crossover_kept=[0]
    boards=load(root/"boards.json")
    tasks=[]
    for kind in CONNECTORS:
        bs=list(boards.get("live",{}).get(kind,[]))
        if a.all:bs+=list(boards.get("candidates",{}).get(kind,[]))
        for b in unique(bs):tasks.append((kind,b))
    if not a.no_open_boards:
        enabled=boards.get("open_boards",list(OPEN))
        for k in enabled:
            if k not in OPEN:raise SystemExit("Unknown open board: "+str(k))
            tasks.append((k,None))
    feeds=boards.get("weworkremotely_feeds",["https://weworkremotely.com/remote-jobs.rss"])

    def run_task(t):
        kind,b=t
        try:
            if kind in CONNECTORS:items=company_board(kind,b)
            elif kind in ("arbeitnow","himalayas","weworkremotely"):items=open_board_rest(kind,feeds)
            else:items=open_board(kind,feeds)
            kept=[]
            for raw in items:
                c=normalize(raw,"ats")
                c["source"]=kind;c["ats"]=kind
                if not c["url"] or not c["title"]:continue
                title_match=any(first(c["title"],list(cf.get("keywords") or [])+list(cf.get("category_keywords") or []))
                                and not first(c["title"],cf.get("exclude_keywords")) for cf in cfgs.values())
                loc_ok=any(location_bucket(c,cf)[0] in ("local","remote") for cf in cfgs.values())
                if c["employment_type"]:
                    pass
                # Employment labels differ across providers; leave comparison to the reviewer.
                c.pop("employment_type",None)
                c["id"]=hashlib.sha256(url_key(c["url"]).encode()).hexdigest()[:16]
                c["title_match"]=bool(title_match);c["loc_ok"]=bool(loc_ok)
                if title_match and loc_ok:kept.append(c)
                elif not title_match and loc_ok and crossover_keep(c,cfgs,answers,skills):
                    # Skill crossover: off-keyword title, acceptable location, and the
                    # description overlaps verified skills (or is missing and gets checked later).
                    c["skill_crossover_candidate"]=True
                    kept.append(c);crossover_kept[0]+=1
            return {"source":kind,"board":b,"endpoint":json.dumps(b) if isinstance(b,list) else (b or kind),
                    "http":200,"n":len(items),"kept":len(kept),"note":"ok"},kept
        except FetchError as e:
            return {"source":kind,"board":b,"http":e.code,"n":0,"kept":0,"note":e.note},[]
        except Exception as e:
            return {"source":kind,"board":b,"http":0,"n":0,"kept":0,"note":f"{type(e).__name__}: {e}"},[]

    with ThreadPoolExecutor(max_workers=8) as ex:
        results=list(ex.map(run_task,tasks))
    hits=[c for _,items in results for c in items]
    print(f"crossover candidates kept {crossover_kept[0]}")
    fresh=fresh_cards(hits,root,"ats")
    save(run/"hits.json",fresh)
    save(run/"source_status.json",[s for s,_ in results])
    print(f"sources {len(tasks)} matched {len(hits)} fresh {len(fresh)} failed {sum(s['http']!=200 for s,_ in results)}")
    return 0

if __name__=="__main__":
    sys.exit(main())
