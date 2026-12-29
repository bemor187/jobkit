#!/usr/bin/env python3
"""Write a plain-text run summary from decision files and the current application log.
Usage: run_summary.py --decisions decisions.json [more.json] --out run_summary.md
Optional --notes notes.json: {"sign_in_blocks":[...],"resume_gaps":[...],"source_notes":[...]}
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

from collections import Counter
import skill_crossover as sx

def main():
    ap=parser(__doc__)
    ap.add_argument("--decisions",nargs="+",required=True)
    ap.add_argument("--out",required=True)
    ap.add_argument("--notes")
    ap.add_argument("--deferred",nargs="+",help="crossover_deferred files from score_decide (default: <decisions stem>.crossover_deferred.json beside each decisions file)")
    a=ap.parse_args()
    root=root_of(a)
    ds=[]
    ix=Index()
    for p in a.decisions:
        for d in load(p):
            if not ix.seen(d):
                ds.append(d); ix.add_card(d)
    rows=read_log(root)
    log= __import__("log")
    applied=[]
    for d in ds:
        if any(r["status"]=="applied" for r in log.matches(rows,d.get("company"),d.get("title"),d.get("url"))):
            applied.append(d)
    applied_ids={d["id"] for d in applied}
    notes=load(a.notes,{}) if a.notes else {}
    def label(d):
        return f"- {d['company']} — {d['title']} ({d.get('score')}/10): {d.get('url','')} — {d.get('reason','')}"
    skipped=[d for d in ds if d["status"]=="skipped" and d["id"] not in applied_ids]
    review=[d for d in ds if d["status"]=="manual_review" and d["id"] not in applied_ids]
    pending=[d for d in ds if d["status"]=="to_apply" and d["id"] not in applied_ids]
    lines=[f"Found: {len(ds)}",f"Applied: {len(applied)}"]
    def section(title,items):
        lines.append(title)
        lines.extend(items or ["- None"])
    if applied: lines.extend(label(d) for d in applied)
    section(f"Ready to apply, not submitted: {len(pending)}",[label(d) for d in pending])
    section(f"Skipped: {len(skipped)}",[label(d) for d in skipped])
    section(f"Manual-review leads: {len(review)}",[label(d) for d in review])
    cross=[d for d in ds if sx.is_crossover_decision(d)]
    cross_review=[d for d in cross if d["status"]=="manual_review"]
    deferred=[];seen_def=set()
    for p in list(a.decisions)+list(a.deferred or []):
        p=Path(p)
        dp=p if p in [Path(x) for x in (a.deferred or [])] else p.with_name(p.stem+".crossover_deferred.json")
        if dp.exists():
            for c in load(dp,[]):
                k=url_key(c.get("url")) or str(c.get("id"))
                if k not in seen_def and not ix.seen(c):
                    seen_def.add(k);deferred.append(c)
    overlap_skipped=[d for d in ds if "skill overlap (" in str(d.get("reason") or "") and d not in cross]
    lines.append(f"Skill crossover: {len(cross)} ({len(cross_review)} in manual review, {sum(1 for d in cross if d['status']=='skipped')} skipped after review)")
    lines.append(f"Off-keyword jobs with skill overlap skipped by rules or reviewer: {len(overlap_skipped)}")
    lines.extend(label(d) for d in cross)
    lines.append(f"Skill crossover not checked yet (description unavailable, not logged): {len(deferred)}")
    lines.extend(f"- {c.get('company','')} — {c.get('title','')}: {c.get('url','')} — {c.get('reason','')}" for c in deferred)
    section("Sign-in blocks: ",["- "+str(x) for x in notes.get("sign_in_blocks",[])])
    section("Resume gaps: ",["- "+str(x) for x in notes.get("resume_gaps",[])])
    if notes.get("source_notes"):
        section("Source notes: ",["- "+str(x) for x in notes["source_notes"]])
    p=Path(a.out);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(chr(10).join(lines)+chr(10),encoding="utf-8")
    print(chr(10).join(lines))

if __name__=="__main__":
    main()
