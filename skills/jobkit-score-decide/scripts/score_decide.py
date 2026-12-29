#!/usr/bin/env python3
"""Convert judgments into stable scored decisions.
judgments.json: [{"id","category","components":{name:0-10},"status":"to_apply|manual_review|skipped","reason":"..."}]
Optional judgment fields:
  salary: verified pay text
  resolved_findings: exact automatic finding texts the reviewer has checked
Use --auto to generate baseline judgments for every card lacking a judgment.
Exit 2 if a judgment refers to an unknown card.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

from rules import evaluate, parse_pay
from validate_setup import require_ready
import skill_crossover as sx

def baseline(c,cfg,ans):
    w=cfg["scoring_weights"]
    text=" ".join([c.get("title",""),c.get("description","")])
    edu=ans.get("education") or {}
    skills=[x for x in (edu.get("skill_years") or {}) if isinstance(x,str)]
    profile=(Path(BASE)/"master_resume.md").read_text(encoding="utf-8") if BASE else ""
    terms=list(cfg.get("keywords") or [])+list(cfg.get("category_keywords") or [])
    title_hits=sum(1 for t in terms if has(c.get("title"),t))
    skill_hits=[s for s in skills if has(text,s)]
    skill=5.0 if title_hits else 2.0
    if title_hits and skill_hits: skill=min(10.0,7.0+len(skill_hits))
    elif title_hits:
        # Match words in the title against the verified profile, conservatively.
        words=[x for x in norm(c.get("title")).split() if len(x)>3]
        if words and all(has(profile,x) for x in words): skill=7.0
    pay=parse_pay(c.get("salary"),cfg)
    comp=ans.get("compensation") or {}
    floor=cfg["pay_floor"]["annual"]
    if not pay: pays=5
    elif pay[1]<floor: pays=2
    elif comp.get("currency")==cfg["pay_floor"]["currency"] and pay[1]>=comp.get("desired_annual",floor): pays=9
    else: pays=7
    b,why=location_bucket(c,cfg)
    loc=10 if b in ("local","remote") and "unlisted" not in why else (5 if b!="other" else 1)
    action,_,_=evaluate(c,cfg,ans)
    values={"skill_match":skill,"pay":pays,"location":loc,
            "entry_accessibility":5 if action else 8,
            "skill_stacking":min(10,5+len(skill_hits))}
    return {k:values.get(k,5) for k in w}

BASE=None

def main():
    global BASE
    ap=parser(__doc__)
    ap.add_argument("--cards",required=True)
    ap.add_argument("--judgments",required=True)
    ap.add_argument("--out",required=True)
    ap.add_argument("--threshold",type=float)
    ap.add_argument("--auto",action="store_true")
    ap.add_argument("--deferred-out",help="where to write off-keyword cards whose description is still missing "
                    "(default: <out stem>.crossover_deferred.json beside --out); these are not decided or logged")
    a=ap.parse_args()
    root=root_of(a); BASE=root
    require_ready(root)
    cfgs=configs(root)
    ans=load(root/"standard_answers.json")
    cards=[normalize(c) for c in load(a.cards)]
    byid={c["id"]:c for c in cards}
    js={}
    for j in load(a.judgments):
        jid=str(j["id"])
        if jid in js:
            raise SystemExit(f"Duplicate judgment id: {jid}")
        js[jid]=j
    missing=[j for j in js if j not in byid]
    if missing:
        print("MISSING card ids:",missing,file=sys.stderr)
        return 2
    ix=log_index(root)
    out=[]
    skills=sx.verified_skills(root,ans)
    deferred=[]
    for cid,c in byid.items():
        j=js.get(cid)
        automatic=False
        x=None
        if not sx.title_matches(c.get("title") or "",cfgs):
            xcat,_=choose_config(c,cfgs)
            x=sx.crossover(c,cfgs[(j or {}).get("category") if (j or {}).get("category") in cfgs else xcat],cfgs,skills)
            xcfg=cfgs[(j or {}).get("category") if (j or {}).get("category") in cfgs else xcat]
            if x["status"]=="pending" and evaluate(c,xcfg,ans)[0]!="skip":
                # Off-keyword title and no description yet: cannot tell whether skills cross over.
                # Leave it undecided (and unlogged) so a later run can check it once the description is fetched.
                saved=dict(c)
                saved.update(dict(id=cid,title=c["title"],company=c["company"],location=c["location"],url=c["url"],
                    platform=c.get("platform") or "",reason=sx.pending_reason(x["skills"]),title_skills=x["skills"]))
                deferred.append(saved)
                continue
        if j is None and x is not None and x["status"] in ("crossover","no_overlap","pending"):
            # Crossover candidates need no hand-written judgment; they are decided below.
            cat0,_=choose_config(c,cfgs)
            j={"id":cid,"category":cat0,"components":baseline(c,cfgs[cat0],ans),"status":"manual_review",
               "reason":"skill crossover candidate" if x["status"]!="no_overlap" else "title does not match configured keywords"}
        if j is None:
            if not a.auto:
                raise SystemExit(f"No judgment for card {cid}. Add one or use --auto.")
            cat,cfg=choose_config(c,cfgs)
            j={"id":cid,"category":cat,"components":baseline(c,cfg,ans),"status":"to_apply","reason":"baseline score; verify fit against the full posting"}
            automatic=True
        cat=j.get("category") or c.get("category")
        if cat not in cfgs:
            raise SystemExit(f"Unknown category for {cid}: {cat}")
        cfg=cfgs[cat]
        if j.get("salary"):
            c["salary"]=clean(j["salary"])
        W=cfg["scoring_weights"]
        comp=j["components"]
        if isinstance(comp,list):
            if len(comp)!=len(W): raise SystemExit(f"Wrong number of components for {cid}")
            comp=dict(zip(W,comp))
        if set(comp)!=set(W):
            raise SystemExit(f"Components for {cid} must be exactly {list(W)}")
        for k,v in comp.items():
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=10:
                raise SystemExit(f"Component {k} for {cid} must be between 0 and 10")
        score=round(sum(W[k]*comp[k] for k in W),2)
        st=j["status"]
        if st not in ("to_apply","manual_review","skipped"):
            raise SystemExit(f"Invalid decision status: {st}")
        reasons=[clean(j.get("reason") or "")]
        _,_,findings=evaluate(c,cfg,ans)
        resolved=set(j.get("resolved_findings") or [])
        for action,reason in findings:
            if reason in resolved and action!="skip":
                continue
            if reason not in "; ".join(reasons):
                reasons.append(reason)
            if action=="skip":
                st="skipped"
            elif action=="manual_review" and st=="to_apply":
                st="manual_review"
        threshold=float(cfg.get("min_auto_apply_score",7.0))
        if a.threshold is not None:
            # A command-line threshold may only make the configured rule stricter.
            threshold=max(threshold,a.threshold)
        if st=="to_apply" and score<threshold:
            st="skipped" if score<threshold-2 else "manual_review"
            reasons.append(f"below threshold {threshold:g}")
        if automatic and st=="to_apply":
            # Baseline matching is not a substitute for reading and judging the posting.
            st="manual_review"
            reasons.append("automatic baseline requires review")
        if not c.get("description") and st=="to_apply":
            st="manual_review"
            reasons.append("full job description unavailable")
        if not c.get("salary") and "pay unlisted" not in "; ".join(reasons).lower():
            reasons.append("pay unlisted")
        xo_hits=None
        if x is not None and x["status"]=="crossover" and st!="skipped":
            # Never auto-apply a crossover job.
            xo_hits=x["skills"]
            st="manual_review"
            note=sx.crossover_reason(xo_hits)
            reasons=[note]+[r for r in reasons if r and not r.startswith(sx.CROSSOVER_PREFIX)
                            and r not in ("skill crossover candidate","automatic baseline requires review")]
        elif x is not None and x["status"]=="crossover":
            # Skill overlap exists, but a hard rule, the threshold, or the reviewer skipped it; the skip stands.
            reasons=[r for r in reasons if r and r != "skill crossover candidate"]
            reasons.append("skill overlap ("+", ".join(x["skills"])+") not routed to review because the job is skipped")
        elif x is not None and x["status"] in ("no_overlap","pending","disabled"):
            # Off-keyword title without enough verified-skill overlap: skipped, as before.
            st="skipped"
            reasons=[r for r in reasons if r != "skill crossover candidate"]
            if "title does not match configured keywords" not in "; ".join(reasons):
                reasons.append("title does not match configured keywords")
            if x["status"]=="no_overlap":
                reasons.append(f"verified-skill overlap {len(x['skills'])} below minimum {x['min_overlap']}")
        d=dict(id=cid,title=c["title"],company=c["company"],location=c["location"],
            url=c["url"],salary=c.get("salary") or None,category=cat,components=comp,
            score=score,status=st,reason="; ".join(x for x in reasons if x),
            already_logged=ix.seen(c),platform=c.get("platform") or "")
        if xo_hits is not None:
            d["skill_crossover"]=xo_hits
        out.append(d)
    save(a.out,out)
    dp=Path(a.deferred_out) if a.deferred_out else Path(a.out).with_name(Path(a.out).stem+".crossover_deferred.json")
    save(dp,deferred)
    for d in sorted(out,key=lambda d:-d["score"]):
        print(d["score"],d["status"],d["company"],"|",d["title"],"LOGGED" if d["already_logged"] else "",
              "CROSSOVER" if d.get("skill_crossover") else "")
    nx=sum(1 for d in out if d.get("skill_crossover"))
    print(f"crossover {nx} (manual_review {sum(1 for d in out if d.get('skill_crossover') and d['status']=='manual_review')}, "
          f"skipped by rules {sum(1 for d in out if d.get('skill_crossover') and d['status']=='skipped')}) "
          f"crossover_deferred {len(deferred)} -> {dp}")
    return 0

if __name__=="__main__":
    sys.exit(main())
