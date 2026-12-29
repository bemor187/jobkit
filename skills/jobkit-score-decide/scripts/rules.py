#!/usr/bin/env python3
"""Evaluate user-configured hard rules. Returns (action or None, reasons)."""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *


CURRENCY_SYMBOLS={"USD":"$","EUR":"€","GBP":"£","CAD":"$","AUD":"$","NZD":"$"}

def parse_pay(salary, cfg):
    """Return (minimum annual, maximum annual) or None when unclear.
    Only ranges with an explicit pay period are evaluated."""
    if not salary:
        return None
    s=str(salary).strip()
    low=s.lower().replace(",","")
    pf=cfg.get("pay_floor") or {}
    cur=(pf.get("currency") or "").upper()
    codes=set(re.findall(r"\b(USD|EUR|GBP|CAD|AUD|NZD|CHF|JPY|INR|SEK|NOK|DKK|MXN|BRL|SGD)\b",s.upper()))
    if codes and cur and codes != {cur}:
        return None
    symbols=set(re.findall(r"[$€£₹¥]",s))
    if symbols and (len(symbols)>1 or next(iter(symbols)) != CURRENCY_SYMBOLS.get(cur)):
        return None
    hours=cfg.get("hours_per_year") or 2080
    if re.search(r"per\s*hour|an?\s+hour|/\s*h(?:ou)?r?\b|\bhourly\b|\bhr\b",low):
        factor=hours
    elif re.search(r"per\s*(?:year|annum)|a\s+year|/\s*(?:yr|year)\b|\bannual(?:ly)?\b|\byearly\b|\bper\s+yr\b",low):
        factor=1
    elif re.search(r"per\s*month|a\s+month|/\s*(?:mo|month)\b|\bmonthly\b",low):
        factor=12
    elif re.search(r"per\s*week|a\s+week|/\s*(?:wk|week)\b|\bweekly\b",low):
        factor=52
    elif re.search(r"per\s*day|a\s+day|/\s*day\b|\bdaily\b",low):
        factor=hours/8
    else:
        return None
    nums=[]
    for m in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(k)?\b",low):
        v=float(m.group(1))
        if m.group(2): v*=1000
        nums.append(v)
    if not nums or len(nums)>2:
        return None
    # Handle ranges written as 60-80k.
    if len(nums)==2 and re.search(r"\d\s*[-–—]\s*[$€£]?\s*\d+(?:\.\d+)?\s*k\b",low) and nums[0]<1000:
        nums[0]*=1000
    # Hourly floor is independent if the user supplied one.
    if factor == hours and re.search(r"hour|/\s*h(?:ou)?r?\b|\bhr\b",low):
        ph=pf.get("hourly")
        pa=pf.get("annual")
        if ph and pa:
            factor=pa/ph
        elif ph == 0:
            factor=hours
    return min(nums)*factor,max(nums)*factor

def clauses(text):
    return [x.strip() for x in re.split(r"[\n.;!?]+",text or "") if x.strip()]

NEG=re.compile(r"\b(?:no|not|without)\b.{0,35}\b(?:required|needed|necessary)\b|\b(?:does not|do not|doesn't|don't|no need to)\s+(?:require|need)\b|\bno\s+(?:security\s+)?clearance\b",re.I)
PREFERRED=re.compile(r"\b(preferred|nice to have|a plus|bonus|desirable|optional)\b",re.I)

def evaluate(card,cfg,answers):
    findings=[]
    def add(action,reason):
        if action and action!="allow":
            findings.append((action,reason))
    title=card.get("title") or ""
    company=card.get("company") or ""
    desc=card.get("description") or ""
    full=title+"\n"+desc
    pref=answers.get("preferences") or {}
    edu=answers.get("education") or {}

    if card.get("closed"):
        add("skip","posting closed")
    excluded=first(title,list(cfg.get("exclude_keywords") or [])+list(pref.get("excluded_job_terms") or []))
    if excluded: add("skip",f"excluded title term: {excluded}")
    company_ex=first(company,list(cfg.get("excluded_companies") or [])+list(pref.get("excluded_companies") or []))
    if company_ex: add("skip",f"excluded company: {company_ex}")
    bucket,why=location_bucket(card,cfg)
    if bucket=="other":
        add("manual_review" if not card.get("location") else "skip",why)
    elif "unlisted" in why:
        add("manual_review",why)

    deal=first(full,cfg.get("dealbreakers"))
    if deal: add("skip",f"dealbreaker: {deal}")
    if cfg.get("employment_types") and card.get("employment_type"):
        if norm(card["employment_type"]) not in {norm(x) for x in cfg["employment_types"]}:
            add("skip","employment type not accepted")

    salary=card.get("salary") or card.get("sal")
    pay=parse_pay(salary,cfg)
    floor=(cfg.get("pay_floor") or {}).get("annual")
    if pay and floor is not None:
        lo,hi=pay
        if hi < floor:
            add(cfg.get("below_floor_action","skip"),"pay below floor")
        elif lo < floor:
            add(cfg.get("crossing_floor_action","manual_review"),"pay range starts below floor")
    elif salary and floor:
        # Ambiguous pay should not silently pass as verified.
        add("manual_review","pay could not be compared automatically; verify amount, period, and currency")
    elif not salary:
        add(cfg.get("unlisted_pay_action","allow"),"pay unlisted")

    terms=[]
    for name,r in (cfg.get("manual_review_triggers") or {}).items():
        if r.get("enabled"):
            for t in r.get("terms") or []:
                terms.append((name,t,r.get("action","manual_review")))
    dr=cfg.get("degree_rule") or {}
    xp=cfg.get("experience_rule") or {}
    lacking=list(dict.fromkeys(list(xp.get("skills_lacking") or [])+list(edu.get("never_claim") or [])))
    for cl in clauses(full):
        if NEG.search(cl): continue
        preferred=bool(PREFERRED.search(cl)) and not re.search(r"\b(required|must|minimum)\b",cl,re.I)
        if preferred: continue
        for name,t,action in terms:
            if has(cl,t):
                add(action,f"{name} trigger: {t}")
        if dr.get("enabled"):
            if re.search(r"\b(bachelor'?s?|master'?s?|doctorate|ph\.?d\.?|associate'?s degree|college degree|university degree|degree required)\b",cl,re.I):
                if re.search(r"\b(required|requires|must|minimum|need|needed)\b",cl,re.I) or re.match(r"^(bachelor|master|doctorate|ph\.?d|associate)",cl,re.I):
                    add(dr.get("action","manual_review"),"degree requirement")
        yrs=xp.get("years")
        if yrs is not None:
            nums=re.findall(r"\b(\d+(?:\.\d+)?)\s*\+?\s*(?:(?:-|–|to)\s*\d+\s*\+?\s*)?(?:years?|yrs?)\b",cl,re.I)
            if nums:
                item=first(cl,lacking)
                if item and min(float(n) for n in nums)>=float(yrs):
                    add(xp.get("action","manual_review"),f"{yrs}+ years requested in a skill or credential not held: {item}")
        for item in edu.get("never_claim") or []:
            if has(cl,item) and re.search(r"\b(required|requires|must have|must hold)\b",cl,re.I):
                add("manual_review",f"requires item on never_claim list: {item}")

    # Deduplicate reasons while preserving order.
    unique=[]
    for f in findings:
        if f not in unique: unique.append(f)
    actions={a for a,_ in unique}
    action="skip" if "skip" in actions else ("manual_review" if "manual_review" in actions else None)
    return action,[r for _,r in unique],unique
