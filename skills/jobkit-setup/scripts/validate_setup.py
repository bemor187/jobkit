#!/usr/bin/env python3
"""Check that onboarding is complete. Exit 1 and list every gap if it is not.
Use --confirm only after the user has reviewed and approved all collected data.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import hashlib

def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)

def valid(v, t):
    if v is None:
        return False
    if isinstance(v, str) and (not v.strip() or "{{TODO" in v):
        return False
    if t == "text": return isinstance(v, str)
    if t == "list": return isinstance(v, list)
    if t == "dict": return isinstance(v, dict)
    if t == "number": return number(v) and v >= 0
    if t == "yesno": return isinstance(v, bool) or (isinstance(v, str) and v.lower() in ("yes","no"))
    if t == "consent": return isinstance(v, bool) or (isinstance(v, str) and v.lower() in ("yes","no","decline","ask","ask each time"))
    if t == "mode": return v in ("review_each","auto_apply")
    if t == "list_or_text": return isinstance(v, (list,str))
    if t == "text_or_dict": return isinstance(v, (str,dict))
    return True

def problems(root, check_confirmation=True):
    root = Path(root)
    err = []
    needed = ["master_resume.md","standard_answers.json","onboarding.json","application_log.csv","source_blocks.json","boards.json","tools/answer_schema.json"]
    for n in needed:
        if not (root/n).exists():
            err.append("missing file: " + n)
    if err:
        return err
    profile = (root/"master_resume.md").read_text(encoding="utf-8")
    if "{{TODO" in profile:
        err.append(f"master_resume.md still has {profile.count('{{TODO')} unanswered placeholders")
    for sec in ["Contact","Professional Summary","Work Experience","Skills","Education","Certifications and Licenses","Verified Extras","Never Claim"]:
        if not re.search(r"^## " + re.escape(sec), profile, re.M):
            err.append("master_resume.md missing section: " + sec)
    try:
        ans = load(root/"standard_answers.json")
        onb = load(root/"onboarding.json")
        schema = load(root/"tools/answer_schema.json")
        boards = load(root/"boards.json")
        read_log(root)
    except (ValueError, SystemExit) as e:
        return err + [str(e)]
    text = json.dumps(ans)
    if "{{TODO" in text:
        err.append("standard_answers.json contains unanswered placeholders")
    for path, spec in schema.items():
        g, f = path.split(".")
        v = (ans.get(g) or {}).get(f)
        if v is None and not spec["required"]:
            continue
        if not valid(v, spec["type"]):
            err.append(f"standard_answers.json: {path} needs a {spec['type']} answer")
    ident = ans.get("identity") or {}
    tz = ident.get("timezone")
    if tz:
        try:
            from zoneinfo import ZoneInfo
            ZoneInfo(tz)
        except Exception:
            err.append("identity.timezone is not a valid IANA time zone")
    for label, v in [("identity.email",ident.get("email")),("preferences.alert_email",(ans.get("preferences") or {}).get("alert_email")),
               ("preferences.employer_account_email",(ans.get("preferences") or {}).get("employer_account_email"))]:
        if isinstance(v,str) and v and "@" not in v:
            err.append(label + " is not an email address")
    comp = ans.get("compensation") or {}
    if number(comp.get("hours_per_year")) and comp["hours_per_year"] <= 0:
        err.append("compensation.hours_per_year must be greater than zero")
    for kind in ("annual","hourly"):
        d, fl = comp.get("desired_"+kind), comp.get("floor_"+kind)
        if number(d) and number(fl) and d < fl:
            err.append(f"compensation.desired_{kind} is below floor_{kind}")
    never = (ans.get("education") or {}).get("never_claim") or []
    for item in never:
        if isinstance(item,str) and item and not has(profile,item):
            err.append(f"master_resume.md does not record never_claim item: {item}")
        if not isinstance(item,str):
            err.append("education.never_claim must contain only text items")

    files = sorted((root/"job_configs").glob("*.json"))
    active = 0
    names = set()
    for p in files:
        try:
            c = load(p)
        except ValueError as e:
            err.append(f"{p.name}: invalid JSON: {e}")
            continue
        if not c.get("active",True):
            continue
        active += 1
        pre = "job_configs/" + p.name + ": "
        cat = c.get("category")
        if not cat or cat in names:
            err.append(pre+"category must be present and unique")
        names.add(cat)
        if not isinstance(c.get("keywords"),list) or not c.get("keywords"):
            err.append(pre+"keywords is empty")
        for k in ("local_enabled","onsite_enabled","hybrid_enabled"):
            if not isinstance(c.get(k),bool):
                err.append(pre+k+" must be true or false")
        rem = c.get("remote") or {}
        if not isinstance(rem.get("enabled"),bool):
            err.append(pre+"remote.enabled must be true or false")
        if c.get("local_enabled"):
            if not c.get("locations"):
                err.append(pre+"local search needs locations")
            if not number(c.get("radius_miles")) or c.get("radius_miles",0)<0:
                err.append(pre+"radius_miles is required")
        if rem.get("enabled") and not rem.get("allowed_regions"):
            err.append(pre+"remote.enabled needs remote.allowed_regions")
        if c.get("local_enabled") is False and rem.get("enabled") is False:
            err.append(pre+"enable local or remote search")
        pf = c.get("pay_floor") or {}
        for k in ("annual","hourly"):
            if not number(pf.get(k)) or pf.get(k,0)<0:
                err.append(pre+"pay_floor."+k+" is required")
        if not pf.get("currency"):
            err.append(pre+"pay_floor.currency is required")
        if not number(c.get("hours_per_year")) or c.get("hours_per_year",0)<=0:
            err.append(pre+"hours_per_year must be greater than zero")
        th = c.get("min_auto_apply_score")
        if not number(th) or not 0 <= th <= 10:
            err.append(pre+"min_auto_apply_score must be between 0 and 10")
        w = c.get("scoring_weights") or {}
        if not w or any(not number(x) or x<0 for x in w.values()) or abs(sum(w.values())-1)>0.001:
            err.append(pre+"scoring_weights must be non-negative and sum to 1")
        rules = list((c.get("manual_review_triggers") or {}).values())
        rules += [c.get("degree_rule") or {}, c.get("experience_rule") or {}]
        for r in rules:
            if r.get("action") not in ("skip","manual_review"):
                err.append(pre+"every trigger action must be skip or manual_review")
                break
        if not isinstance((c.get("degree_rule") or {}).get("enabled"),bool):
            err.append(pre+"degree_rule.enabled must be true or false")
        if not number((c.get("experience_rule") or {}).get("years")):
            err.append(pre+"experience_rule.years is required")
        for k in ("below_floor_action","crossing_floor_action","unlisted_pay_action"):
            if c.get(k) not in ("skip","manual_review","allow"):
                err.append(pre+k+" must be skip, manual_review, or allow")
        if not c.get("platforms"):
            err.append(pre+"platforms is empty")
    if not active:
        err.append("no active job category configs")

    pref = ans.get("preferences") or {}
    platforms = pref.get("platforms") or []
    allowed = {"indeed","linkedin","glassdoor","ats","email_alerts"}
    if not platforms:
        err.append("preferences.platforms must enable at least one source")
    for p in platforms:
        if p not in allowed:
            err.append(f"unknown platform {p}; use indeed, linkedin, glassdoor, ats, or email_alerts")
    accounts = onb.get("accounts") or {}
    required_accounts = [p for p in ("indeed","linkedin","glassdoor") if p in platforms]
    alert_src = str(pref.get("alert_source") or "bot_inbox").lower()
    if "email_alerts" in platforms:
        if alert_src not in ("bot_inbox","gmail"):
            err.append("preferences.alert_source must be bot_inbox or gmail")
        required_accounts.append("gmail" if alert_src=="gmail" else "bot_inbox")
    for name in ("indeed","linkedin","glassdoor","gmail","bot_inbox"):
        ac = accounts.get(name) or {}
        st = ac.get("status")
        if name in required_accounts:
            if st != "connected" or not ac.get("verified_account"):
                err.append(f"onboarding.json: {name} must be connected and its account verified")
        elif st not in ("connected","disabled"):
            err.append(f"onboarding.json: record {name} as connected or disabled")
    if "email_alerts" in platforms:
        src_name = "gmail" if alert_src=="gmail" else "bot_inbox"
        g = (accounts.get(src_name) or {}).get("verified_account")
        if g:
            ae = str(pref.get("alert_email") or "").lower()
            base = lambda a: (a.split("@")[0].split("+")[0]+"@"+a.split("@")[-1]) if "@" in a else a
            if base(str(g).lower()) != base(ae):
                err.append(f"{src_name} address does not match preferences.alert_email")
        if onb.get("email_alerts_created") is not True:
            err.append("onboarding.json: email_alerts_created must be true")
    if not onb.get("routines_decision"):
        err.append("onboarding.json: routines_decision is unanswered")
    if onb.get("boards_reviewed") is not True:
        err.append("onboarding.json: boards_reviewed must be true")
    if not isinstance(boards.get("live"),dict):
        err.append("boards.json needs a live object")

    if check_confirmation:
        if onb.get("profile_confirmed") is not True:
            err.append("user has not confirmed the completed profile")
        else:
            digest = hashlib.sha256((root/"master_resume.md").read_bytes()).hexdigest()
            if onb.get("master_sha256") != digest:
                err.append("master_resume.md changed after confirmation; review changes with the user and reconfirm")
    return err

def require_ready(root):
    err = problems(root)
    if err:
        print("SETUP INCOMPLETE. Finish jobkit-setup before continuing.", file=sys.stderr)
        for e in err[:30]:
            print(" - " + e, file=sys.stderr)
        if len(err)>30:
            print(f" - ... and {len(err)-30} more",file=sys.stderr)
        raise SystemExit(4)

def main():
    ap=parser(__doc__)
    ap.add_argument("--confirm",action="store_true",help="record the user's approval of the completed data")
    ap.add_argument("--before-confirmation",action="store_true",help="check collected data without requiring final confirmation")
    a=ap.parse_args()
    root=root_of(a)
    err=problems(root,check_confirmation=not(a.confirm or a.before_confirmation))
    if err:
        print(f"NOT READY: {len(err)} items")
        for e in err: print(" - "+e)
        return 1
    if a.confirm:
        p=root/"onboarding.json"
        onb=load(p)
        onb["profile_confirmed"]=True
        onb["confirmed_at"]=now(root).isoformat(timespec="seconds")
        m=root/"master_resume.md"
        onb["master_sha256"]=hashlib.sha256(m.read_bytes()).hexdigest()
        save(p,onb)
        m.chmod(0o444)
    print("READY")
    return 0

if __name__=="__main__":
    sys.exit(main())
