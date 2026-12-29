#!/usr/bin/env python3
"""Apply configured location, keyword, pay, and exclusion rules before manual scoring.
Writes judgments for automatically skipped cards and candidate cards for review.
Usage: bulk_triage.py --cards fresh.json --out judgments.json --candidates candidates.json
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

from rules import evaluate
from validate_setup import require_ready
import skill_crossover as sx

def main():
    ap=parser(__doc__)
    ap.add_argument("--cards",required=True)
    ap.add_argument("--out",required=True)
    ap.add_argument("--candidates",required=True)
    a=ap.parse_args()
    root=root_of(a)
    require_ready(root)
    cfgs=configs(root)
    answers=load(root/"standard_answers.json")
    judgments,candidates=[],[]
    cards=load(a.cards)
    counts={"local":0,"remote":0,"other":0}
    skills=sx.verified_skills(root,answers)
    xo={"crossover":0,"pending":0,"no_overlap":0,"blocked_by_rules":0}
    for raw in cards:
        c=normalize(raw)
        cat,cfg=choose_config(c,cfgs)
        c["category"]=cat
        b,why=location_bucket(c,cfg)
        c["location_bucket"]=b
        counts[b]+=1
        action,reasons,findings=evaluate(c,cfg,answers)
        relevant=False
        for conf in cfgs.values():
            if first(c["title"],list(conf.get("keywords") or [])+list(conf.get("category_keywords") or [])):
                relevant=True
        if not relevant:
            # Skill crossover: an off-keyword title whose text overlaps verified skills
            # is kept for manual review. Hard rules (exclusions, dealbreakers, location,
            # pay) still skip it, and a crossover job is never auto-applied.
            x=sx.crossover(c,cfg,cfgs,skills)
            if x["status"] in ("crossover","pending") and action!="skip":
                xo[x["status"]]+=1
                c["title_keyword_match"]=False
                c["skill_crossover"]=x["skills"]
                c["crossover_pending"]=x["status"]=="pending"
                note=sx.crossover_reason(x["skills"]) if x["status"]=="crossover" else sx.pending_reason(x["skills"])
                c["review_findings"]=[note]+reasons
                candidates.append(c)
                continue
            if x["status"] in ("crossover","pending"):
                xo["blocked_by_rules"]+=1
            elif x["status"]=="no_overlap":
                xo["no_overlap"]+=1
            action="skip"
            reasons=["title does not match configured keywords"]+reasons
        if action=="skip":
            judgments.append({"id":c["id"],"category":cat,"salary":c["salary"],
                "components":{k:0 for k in cfg["scoring_weights"]},
                "status":"skipped","reason":"; ".join(reasons)})
        else:
            c["review_findings"]=reasons
            candidates.append(c)
    save(a.out,judgments)
    save(a.candidates,candidates)
    print(f"total {len(cards)} local {counts['local']} remote {counts['remote']} other {counts['other']} skipped {len(judgments)} candidates {len(candidates)} "
          f"crossover {xo['crossover']} crossover_pending {xo['pending']} crossover_blocked_by_rules {xo['blocked_by_rules']}")

if __name__=="__main__":
    main()
