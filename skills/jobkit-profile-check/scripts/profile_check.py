#!/usr/bin/env python3
"""Check that the master profile and each enabled job-board profile are complete.

Profiles checked:
  master    <root>/master_resume.md and <root>/standard_answers.json
  indeed    <root>/profiles/indeed.json     (snapshot saved by the bot from the browser)
  linkedin  <root>/profiles/linkedin.json
  glassdoor <root>/profiles/glassdoor.json  (only when glassdoor is an enabled platform)

Board snapshot format (<root>/profiles/<platform>.json), one JSON object:
  platform         "indeed" | "linkedin" | "glassdoor"
  checked_at       ISO-8601 time the page was read, e.g. "2026-12-29T11:40:00-05:00"
  headline         headline / title shown under the name ("" if empty)
  summary          About / summary text ("" if empty)
  work_history     [{"title","company","location","start","end","description"}]
  education        [{"school","degree","field","start","end"}]
  skills           ["skill", ...]  (strings, or {"name": "skill"} objects)
  certifications   [{"name","issuer","date"}]  (or plain strings)
  location         location shown on the profile
  preferences      {"job_titles":[], "job_types":[], "locations":[], "remote":null,
                    "min_pay":"", "open_to_work":null}   (any subset; {} if not shown)
  resume_uploaded  true | false | null (null = could not tell)
  visibility       "public" | "recruiters" | "private" | "unknown" | site-specific text
  source_url       optional, the page that was read
  notes            optional, e.g. "skills section collapsed; only 5 of 12 visible"
A missing key means "not captured" and is reported as unknown, never as complete.
A missing file means the board profile is "not checked yet".

Usage:
  profile_check.py [--root ROOT] [--json] [--platform indeed ...] [--stale-days 30]
Exit code: 0 when every checked profile is complete, 1 when anything is missing,
weak, inconsistent, or not checked yet, 2 on unreadable input.

Suggestions use only verified facts from the master profile. When the user has to
supply something, the suggestion is phrased as a question to ask them.
Python standard library only.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import datetime
import skill_crossover as sx

BOARDS = ("indeed", "linkedin", "glassdoor")
BOARD_NAMES = {"indeed": "Indeed", "linkedin": "LinkedIn", "glassdoor": "Glassdoor"}
SNAPSHOT_KEYS = ["platform", "checked_at", "headline", "summary", "work_history", "education", "skills",
                 "certifications", "location", "preferences", "resume_uploaded", "visibility"]
NONE_WORDS = sx.NONE_WORDS

def filled(v):
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip()) and "{{TODO" not in v
    if isinstance(v, (list, dict)):
        return True
    return True

def is_none_text(s):
    return clean(s).strip(" .").lower() in NONE_WORDS

def issue(level, item, problem, suggestion, **extra):
    d = {"level": level, "item": item, "problem": problem, "suggestion": suggestion}
    d.update(extra)
    return d

# ---------------------------------------------------------------- master resume

def parse_master(md):
    secs = sx.sections(md)
    contact = {}
    for ln in secs.get("Contact", []):
        m = re.match(r"^\s*[-*]\s+([^:]+):\s*(.*)$", ln)
        if m:
            contact[m.group(1).strip().lower()] = m.group(2).strip()
    def body(name):
        return [ln for ln in secs.get(name, []) if ln.strip() and not ln.strip().startswith(">")]
    roles = []
    work = secs.get("Work Experience (Canonical)", [])
    cur = None
    no_work = any(is_none_text(ln) or re.match(r"^\s*no work experience", ln, re.I) for ln in work)
    for ln in work:
        if re.match(r"^###\s+", ln):
            cur = {"heading": ln.strip("# ").strip(), "fields": {}, "bullets": []}
            roles.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^\s*-\s+([^:]+):\s*(.*)$", ln)
        if m and not ln.startswith("  "):
            cur["fields"][m.group(1).strip().lower()] = m.group(2).strip()
            cur["_last"] = m.group(1).strip().lower()
            continue
        if re.match(r"^\s+[-*]\s+", ln) and cur.get("_last", "").startswith("verified responsibilities"):
            if filled(ln.strip()[2:]):
                cur["bullets"].append(ln.strip()[2:].strip())
    edu = []
    ecur = None
    for ln in secs.get("Education", []):
        m = re.match(r"^\s*-\s+([^:]+):\s*(.*)$", ln)
        if m:
            key = m.group(1).strip().lower()
            if key == "institution" or ecur is None:
                ecur = {}
                edu.append(ecur)
            ecur[key] = m.group(2).strip()
    certs = []
    cert_none = False
    for ln in secs.get("Certifications and Licenses", []):
        m = re.match(r"^\s*-\s+(.*)$", ln)
        if m and filled(m.group(1)):
            if is_none_text(m.group(1)):
                cert_none = True
            else:
                certs.append(clean(m.group(1)))
    return {"sections": secs, "contact": contact, "summary": " ".join(clean(x) for x in body("Professional Summary")),
            "roles": roles, "no_work": no_work, "education": edu, "certs": certs, "cert_none": cert_none,
            "skills": sx.resume_skills(md)}

def check_master(root):
    res = {"profile": "master", "status": "complete", "issues": []}
    add = res["issues"].append
    mp, ap = root / "master_resume.md", root / "standard_answers.json"
    if not mp.exists() or not ap.exists():
        for p in (mp, ap):
            if not p.exists():
                add(issue("missing", p.name, "file is missing", f"Run the jobkit setup initializer to create {p.name}, then complete setup."))
        res["status"] = "incomplete"
        return res, {}, {}
    md = mp.read_text(encoding="utf-8")
    try:
        ans = load(ap)
    except ValueError as e:
        add(issue("missing", "standard_answers.json", f"invalid JSON: {e}", "Fix the JSON syntax in standard_answers.json."))
        res["status"] = "incomplete"
        return res, {}, {}
    m = parse_master(md)
    secs = m["sections"]
    for sec in ["Contact", "Professional Summary", "Work Experience (Canonical)", "Skills", "Education",
                "Certifications and Licenses", "Never Claim", "Needs Confirmation"]:
        if sec not in secs:
            add(issue("missing", "section " + sec, "section heading is missing from master_resume.md",
                      f"Add a '## {sec}' section to master_resume.md (see reference/profile_template.md)."))
    todos = md.count("{{TODO")
    if todos:
        add(issue("missing", "placeholders", f"master_resume.md still has {todos} unanswered {{{{TODO}}}} placeholder(s)",
                  "Ask the user: Please provide each item still marked TODO in your master profile, or say None where it does not apply."))

    c = m["contact"]
    for label, key in [("name", "name"), ("city and region", "city and region for resume"), ("phone", "phone"), ("email", "email")]:
        v = next((val for k, val in c.items() if k.startswith(key)), None)
        if not filled(v):
            q = {"name": "What name should appear on your resume?", "city and region": "What city and region should your resume show?",
                 "phone": "What phone number should employers use to reach you?", "email": "What email address should employers use?"}[label]
            add(issue("missing", "contact " + label, "not filled in", "Ask the user: " + q))
    links = next((val for k, val in c.items() if k.startswith("public links")), None)
    if not filled(links):
        add(issue("weak", "contact public links", "not filled in",
                  "Ask the user: Do you have a LinkedIn profile, portfolio, or website link to include, or should this say None?"))

    if not filled(m["summary"]):
        titles = [r["fields"].get("exact title") for r in m["roles"] if filled(r["fields"].get("exact title"))]
        if titles or m["skills"]:
            facts = []
            if titles:
                facts.append("titles " + ", ".join(titles))
            if m["skills"]:
                facts.append("skills " + ", ".join(m["skills"][:8]))
            add(issue("missing", "professional summary", "empty",
                      "Draft a 2-3 sentence summary using only these verified facts (" + "; ".join(facts) + ") and confirm it with the user."))
        else:
            add(issue("missing", "professional summary", "empty",
                      "Ask the user: How would you describe your experience and the kind of work you want, in two or three sentences?"))
    elif len(m["summary"]) < 60:
        add(issue("weak", "professional summary", "very short",
                  "Ask the user: Would you like to expand your summary with your main verified skills or experience?"))

    if not m["roles"] and not m["no_work"]:
        add(issue("missing", "work experience", "no roles listed",
                  "Ask the user: What jobs have you held? For each, what were the employer, exact title, location, and start and end dates? If none, write \"No work experience.\""))
    for r in m["roles"]:
        f = r["fields"]
        label = f.get("exact title") if filled(f.get("exact title")) else r["heading"]
        for key, q in [("employer", "Who was the employer?"), ("exact title", "What was your exact title?"),
                       ("start date", "When did you start (month and year)?"), ("end date", "When did you leave, or is this your current job?")]:
            if not filled(f.get(key)):
                add(issue("missing", f"work experience: {label}", f"{key} not filled in", f"Ask the user about \"{label}\" ({key}): {q}"))
        if not r["bullets"]:
            add(issue("weak", f"work experience: {label}", "no verified responsibilities or achievements",
                      f"Ask the user: What were your main duties and accomplishments as \"{label}\"?"))

    src = sx.skill_sources(root, ans)
    if not m["skills"]:
        if src["skill_years"]:
            add(issue("missing", "skills", "Skills section of master_resume.md is empty",
                      ("Add the verified skills already recorded in education.skill_years to the Skills section: " + ", ".join(src["verified"]) + ".")
                      if src["verified"] else "Ask the user: Which verified skills should appear in your resume's Skills section?"))
        else:
            add(issue("missing", "skills", "no skills listed",
                      "Ask the user: Which skills do you have, and about how many years of experience do you have with each?"))
    sy = (ans.get("education") or {}).get("skill_years")
    if not isinstance(sy, dict) or not sy:
        if m["skills"]:
            add(issue("weak", "education.skill_years", "no verified skill years recorded",
                      "Ask the user: How many years of experience do you have with each resume skill (" + ", ".join(m["skills"][:10]) + "), then record confirmed years in education.skill_years."))
        else:
            add(issue("missing", "education.skill_years", "no verified skills recorded",
                      "Ask the user: Which skills do you have, and about how many years of experience do you have with each?"))
    else:
        # A never_claim or needs_confirmation term is deliberately left off the resume; do not suggest adding it.
        not_in_resume = [s for s in src["skill_years"] if s in src["verified"] and not any(sx.has(r, s) or sx.has(s, r) for r in m["skills"])]
        if not_in_resume and m["skills"]:
            add(issue("weak", "skills consistency", "skills in education.skill_years are not in the resume Skills section: " + ", ".join(not_in_resume),
                      "Add these verified skills to the Skills section of master_resume.md: " + ", ".join(not_in_resume) + "."))
        not_in_years = [s for s in m["skills"] if not any(sx.has(r, s) or sx.has(s, r) for r in src["skill_years"])]
        if not_in_years:
            add(issue("weak", "skills consistency", "resume skills without recorded years: " + ", ".join(not_in_years),
                      "Ask the user: How many years of experience do you have with: " + ", ".join(not_in_years) + "."))
    res["verified_skills"] = src["verified"]
    res["excluded_skills"] = src["excluded"]

    edu = ans.get("education") or {}
    if not m["education"] or not any(filled(e.get("institution")) for e in m["education"]):
        if not any(is_none_text(ln.strip(" -*")) for ln in secs.get("Education", [])):
            add(issue("missing", "education", "no school listed",
                      "Ask the user: What schools did you attend, and what credential or coursework did you complete? If none, write \"None.\""))
    for e in m["education"]:
        if filled(e.get("institution")) and not filled(e.get("credential or coursework")):
            add(issue("weak", "education: " + e["institution"], "credential or coursework not filled in",
                      f"Ask the user: What credential or coursework did you complete at {e['institution']}? Note if no degree was earned."))
    if not filled(edu.get("highest_education")):
        add(issue("weak", "education.highest_education", "not answered", "Ask the user: What is the highest level of education you completed?"))
    if not m["certs"] and not m["cert_none"]:
        add(issue("weak", "certifications", "Certifications and Licenses is empty",
                  "Ask the user: Do you hold any certifications or licenses? If none, write \"None.\""))
    for key, label in [("never_claim", "Never Claim"), ("needs_confirmation", "Needs Confirmation")]:
        if edu.get(key) is None:
            add(issue("weak", "education." + key, "not answered",
                      "Ask the user: " + ("Are there any skills, credentials, or titles you must never claim? If none, answer None." if key == "never_claim"
                                          else "Are there any skills or facts that still need your confirmation before they are used? If none, answer None.")))

    ident = ans.get("identity") or {}
    for key, q in [("email", "What email address should applications use?"), ("phone", "What phone number should applications use?"),
                   ("city", "What city do you live in?"), ("state", "What state or region do you live in?")]:
        if not filled(ident.get(key)):
            add(issue("weak", "identity." + key, "not answered", "Ask the user: " + q))
    loc = ans.get("location") or {}
    if not filled(loc.get("home_base")):
        add(issue("weak", "location.home_base", "not answered", "Ask the user: Where are you based for job searches?"))
    if all(loc.get(k) is None for k in ("accept_remote", "accept_hybrid", "accept_onsite")):
        add(issue("weak", "location arrangements", "remote, hybrid, and onsite preferences unanswered",
                  "Ask the user: Which work arrangements do you accept: remote, hybrid, onsite?"))
    comp = ans.get("compensation") or {}
    if comp.get("floor_annual") is None and comp.get("floor_hourly") is None:
        add(issue("weak", "compensation floor", "no minimum pay recorded", "Ask the user: What is the lowest pay you would accept?"))
    pref = ans.get("preferences") or {}
    if not pref.get("target_roles"):
        add(issue("weak", "preferences.target_roles", "no target roles recorded", "Ask the user: Which job titles are you looking for?"))
    if not pref.get("platforms"):
        add(issue("weak", "preferences.platforms", "no job platforms enabled", "Ask the user: Which job sites should be searched: Indeed, LinkedIn, Glassdoor, company boards?"))
    onb = load(root / "onboarding.json", {})
    if onb.get("profile_confirmed") is not True:
        add(issue("weak", "profile confirmation", "the user has not confirmed the master profile",
                  "Review the master profile with the user and record their confirmation (validate_setup.py --confirm) once they approve."))
    res["status"] = status_of(res["issues"])
    return res, m, ans

def status_of(issues):
    if any(i["level"] == "missing" for i in issues):
        return "incomplete"
    if any(i["level"] in ("weak", "inconsistent", "conflict") for i in issues):
        return "needs improvement"
    return "complete"

# ---------------------------------------------------------------- board snapshots

def names_of(items, keys):
    out = []
    for x in items or []:
        if isinstance(x, str):
            if clean(x):
                out.append({"name": clean(x)})
        elif isinstance(x, dict):
            d = {k: clean(v) for k, v in x.items() if isinstance(v, (str, int, float))}
            if not d.get("name"):
                for k in keys:
                    if d.get(k):
                        d["name"] = d[k]
                        break
            out.append(d)
    return out

def same_skill(a, b):
    return norm(a) == norm(b) or sx.has(a, b) or sx.has(b, a)

def parse_time(s):
    try:
        t = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return t if t.tzinfo else t.astimezone()
    except Exception:
        return None

def check_board(root, platform, m, ans, master_status, stale_days):
    name = BOARD_NAMES[platform]
    path = root / "profiles" / f"{platform}.json"
    res = {"profile": platform, "snapshot": str(path), "status": "complete", "issues": []}
    add = res["issues"].append
    if not path.exists():
        res["status"] = "not checked yet"
        add(issue("not_checked", "snapshot", f"no snapshot at profiles/{platform}.json",
                  f"Open the user's signed-in {name} profile in the browser, save what it shows to profiles/{platform}.json in the snapshot format, and rerun this check. If {name} shows a sign-in wall, CAPTCHA, or block, ask the user to sign in or solve it; do not bypass it."))
        return res
    try:
        snap = load(path)
    except ValueError as e:
        res["status"] = "incomplete"
        add(issue("missing", "snapshot", f"profiles/{platform}.json is not valid JSON: {e}", f"Capture the {name} profile again and save valid JSON."))
        return res
    if not isinstance(snap, dict):
        res["status"] = "incomplete"
        add(issue("missing", "snapshot", "snapshot must be a JSON object", f"Capture the {name} profile again using the snapshot format."))
        return res
    res["checked_at"] = snap.get("checked_at")
    unknown = [k for k in SNAPSHOT_KEYS if k not in snap]
    if unknown:
        add(issue("weak", "snapshot fields", "not captured: " + ", ".join(unknown),
                  f"Read the {name} profile again and record: " + ", ".join(unknown) + ". Use null only when the page does not show the item."))
    t = parse_time(snap.get("checked_at"))
    if "checked_at" in snap and t is None:
        add(issue("weak", "checked_at", "not a valid ISO-8601 time", "Record checked_at as an ISO-8601 time with offset."))
    elif t is not None:
        age = (datetime.datetime.now(datetime.timezone.utc) - t).days
        res["snapshot_age_days"] = age
        if age > stale_days:
            add(issue("weak", "checked_at", f"snapshot is {age} days old", f"Capture the {name} profile again so the check reflects recent edits."))
    if master_status != "complete":
        add(issue("weak", "master profile", f"master profile is {master_status}; comparisons use only the facts it has",
                  "Complete the master profile first so board profiles can be compared against verified facts."))

    src = sx.skill_sources(root, ans)
    verified = src["verified"]
    contact = m.get("contact", {})

    # headline
    if "headline" in snap:
        if not filled(snap.get("headline")):
            titles = [r["fields"].get("exact title") for r in m.get("roles", []) if filled(r["fields"].get("exact title"))]
            targets = (ans.get("preferences") or {}).get("target_roles") or []
            if isinstance(targets, str):
                targets = [targets]
            opts = list(dict.fromkeys([x for x in titles[:1] + list(targets)[:3] if isinstance(x, str) and x]))
            if opts:
                add(issue("missing", "headline", "empty", f"Ask the user: Which headline would you like on {name}? Options based on your verified titles or target roles: " + "; ".join(opts) + "."))
            else:
                add(issue("missing", "headline", "empty", f"Ask the user: What headline would you like on your {name} profile?"))

    # summary
    if "summary" in snap:
        if not filled(snap.get("summary")):
            if filled(m.get("summary")):
                add(issue("missing", "summary", "empty", f"Add the verified Professional Summary from master_resume.md to the {name} summary/About section, after the user approves: \"{m['summary']}\""))
            else:
                add(issue("missing", "summary", "empty", f"Ask the user: How would you describe your experience for your {name} summary? Use only facts they confirm."))
        elif len(clean(snap.get("summary"))) < 60:
            add(issue("weak", "summary", "very short", f"Ask the user: Would you like to expand your {name} summary" + (" using the master profile summary." if filled(m.get("summary")) else ".")))

    # work history
    if "work_history" in snap:
        bw = names_of(snap.get("work_history"), ["title"])
        roles = [r for r in m.get("roles", []) if filled(r["fields"].get("employer")) or filled(r["fields"].get("exact title"))]
        if not bw and roles:
            add(issue("missing", "work history", f"no jobs listed on {name}",
                      f"Add the verified roles from master_resume.md to {name}: " + "; ".join(
                          f"{r['fields'].get('exact title','')} at {r['fields'].get('employer','')}".strip(" at") for r in roles) + "."))
        elif not bw and not roles and not m.get("no_work"):
            add(issue("weak", "work history", f"no jobs listed on {name}, and the master profile has none to compare",
                      "Ask the user: What jobs have you held that should appear on your profiles?"))
        for r in roles:
            emp, ttl = r["fields"].get("employer", ""), r["fields"].get("exact title", "")
            hit = None
            for b in bw:
                bc, bt = b.get("company", ""), b.get("title") or b.get("name", "")
                if (emp and bc and (norm(emp) == norm(bc) or sx.has(bc, emp) or sx.has(emp, bc))) and \
                   (not ttl or not bt or norm(ttl) == norm(bt) or sx.has(bt, ttl) or sx.has(ttl, bt)):
                    hit = b
                    break
                if emp and bc and ttl and bt and norm(ttl) == norm(bt) and difflib.SequenceMatcher(None, norm(emp), norm(bc)).ratio() > 0.8:
                    hit = b
                    break
            if hit is None and bw:
                add(issue("missing", f"work history: {ttl} at {emp}".strip(), f"verified role is not on the {name} profile",
                          f"Add the verified role \"{ttl}\" at \"{emp}\" ({r['fields'].get('start date','')} to {r['fields'].get('end date','')}) to {name}."))
            elif hit is not None:
                if not filled(hit.get("description")) and r.get("bullets"):
                    add(issue("weak", f"work history: {ttl} at {emp}".strip(), f"no description on {name}",
                              f"Add the verified responsibilities from master_resume.md for \"{ttl}\" at \"{emp}\" to the {name} entry."))
                for bk, mk in [("start", "start date"), ("end", "end date")]:
                    if bk in hit and not filled(hit.get(bk)) and filled(r["fields"].get(mk)):
                        add(issue("weak", f"work history: {ttl} at {emp}".strip(), f"{bk} date missing on {name}",
                                  f"Set the {bk} date on {name} to the verified {r['fields'].get(mk)}."))
        for b in bw:
            bc, bt = b.get("company", ""), b.get("title") or b.get("name", "")
            if roles and not any((bc and filled(r["fields"].get("employer")) and (norm(bc) == norm(r["fields"]["employer"]) or sx.has(bc, r["fields"]["employer"]) or sx.has(r["fields"]["employer"], bc)))
                                 or (bt and filled(r["fields"].get("exact title")) and norm(bt) == norm(r["fields"]["exact title"])) for r in roles):
                add(issue("inconsistent", f"work history: {bt} at {bc}".strip(), f"listed on {name} but not in master_resume.md",
                          f"Ask the user: Is \"{bt}\" at \"{bc}\" a job you held? If yes, should it be added to your master profile? Nothing is added until you confirm."))

    # education
    if "education" in snap:
        be = names_of(snap.get("education"), ["school", "institution"])
        me = [e for e in m.get("education", []) if filled(e.get("institution"))]
        if not be and me:
            add(issue("missing", "education", f"no education listed on {name}",
                      f"Add the verified education from master_resume.md to {name}: " + "; ".join(e["institution"] for e in me) + "."))
        for e in me:
            if be and not any(sx.has(b.get("school") or b.get("name", ""), e["institution"]) or sx.has(e["institution"], b.get("school") or b.get("name", "")) for b in be):
                add(issue("missing", "education: " + e["institution"], f"verified school is not on the {name} profile",
                          f"Add the verified education entry for {e['institution']} to {name}."))

    # certifications
    if "certifications" in snap:
        bcert = names_of(snap.get("certifications"), ["name"])
        mc = m.get("certs", [])
        for c in mc:
            cname = re.split(r"\s+[-–|,]\s+|\s*\(", c)[0].strip()
            if not any(sx.has(b.get("name", ""), cname) or sx.has(cname, b.get("name", "")) for b in bcert):
                add(issue("missing", "certification: " + cname, f"verified certification is not on the {name} profile",
                          f"Add the verified certification \"{c}\" to {name}."))
        for b in bcert:
            if not any(sx.has(c, b.get("name", "")) or sx.has(b.get("name", ""), re.split(r"\s+[-–|,]\s+|\s*\(", c)[0].strip()) for c in mc):
                add(issue("inconsistent", "certification: " + b.get("name", ""), f"listed on {name} but not in master_resume.md",
                          f"Ask the user: Do you hold \"{b.get('name','')}\"? If yes, should it be added to your master profile? Nothing is added until you confirm."))

    # skills
    skills_report = {"board_skills": [], "verified_missing_on_board": [], "board_not_in_master": [],
                     "never_claim_on_board": [], "needs_confirmation_on_board": []}
    if "skills" not in snap or snap.get("skills") is None:
        add(issue("missing", "skills", f"skills were not captured from {name}",
                  f"Open the {name} skills section (expand \"show more\" if present) and record every listed skill in profiles/{platform}.json."))
    else:
        bs = [b["name"] for b in names_of(snap.get("skills"), ["name", "skill"])]
        skills_report["board_skills"] = bs
        if not bs and verified:
            add(issue("missing", "skills", f"no skills listed on {name}",
                      f"Add the verified skills to {name}: " + ", ".join(verified) + "."))
        missing = [s for s in verified if not any(same_skill(s, b) for b in bs)]
        if missing and bs:
            skills_report["verified_missing_on_board"] = missing
            add(issue("missing", "skills", f"verified skills missing from {name}: " + ", ".join(missing),
                      f"Add these verified skills to the {name} skills: " + ", ".join(missing) + "."))
        elif missing:
            skills_report["verified_missing_on_board"] = missing
        extra = [b for b in bs if not any(same_skill(s, b) for s in verified + src["skill_years"] + src["resume_skills"])]
        never, needs = src["never_claim"], src["needs_confirmation"]
        flagged = set()
        for b in bs:
            t = sx.blocked_by(b, never)
            if t:
                flagged.add(b)
                skills_report["never_claim_on_board"].append(b)
                add(issue("conflict", "skill: " + b, f"on {name} but matches never_claim term \"{t}\"",
                          f"Ask the user: \"{b}\" is on your never-claim list but appears on {name}. Should it be removed from {name}?"))
                continue
            t = sx.blocked_by(b, needs)
            if t:
                flagged.add(b)
                skills_report["needs_confirmation_on_board"].append(b)
                add(issue("conflict", "skill: " + b, f"on {name} but matches needs_confirmation term \"{t}\"",
                          f"Ask the user: Can you confirm \"{b}\"? It is listed on {name} but still marked as needing confirmation."))
        extra = [b for b in extra if b not in flagged]
        if extra:
            skills_report["board_not_in_master"] = extra
            add(issue("inconsistent", "skills", f"listed on {name} but not verified in the master profile: " + ", ".join(extra),
                      "Ask the user: Do you have " + ", ".join(f"\"{b}\"" for b in extra) + "? If yes, should " + ("it" if len(extra) == 1 else "they") + " be added to your master profile as " + ("a verified skill" if len(extra) == 1 else "verified skills") + "? Nothing is added until you confirm."))
        # never_claim / needs_confirmation anywhere else on the profile
        text_parts = [str(snap.get("headline") or ""), str(snap.get("summary") or "")]
        for w in names_of(snap.get("work_history"), ["title"]):
            text_parts += [str(w.get("title", "")), str(w.get("description", ""))]
        text_parts += [b.get("name", "") for b in names_of(snap.get("certifications"), ["name"])]
        blob = "\n".join(text_parts)
        for t in never:
            if sx.has(blob, t):
                skills_report["never_claim_on_board"].append(t)
                add(issue("conflict", "never_claim term: " + t, f"appears in the {name} headline, summary, experience, or certifications",
                          f"Ask the user: \"{t}\" is on your never-claim list but appears on {name}. Should it be removed?"))
        for t in needs:
            if sx.has(blob, t):
                skills_report["needs_confirmation_on_board"].append(t)
                add(issue("conflict", "needs_confirmation term: " + t, f"appears in the {name} headline, summary, experience, or certifications",
                          f"Ask the user: Can you confirm \"{t}\"? It appears on {name} but is still marked as needing confirmation."))
    res["skills"] = skills_report

    # location
    if "location" in snap and not filled(snap.get("location")):
        home = (ans.get("location") or {}).get("home_base")
        city = ", ".join(x for x in [(ans.get("identity") or {}).get("city"), (ans.get("identity") or {}).get("state")] if filled(x))
        known = home if filled(home) else city
        if filled(known):
            add(issue("weak", "location", "empty", f"Set the {name} location to the verified home base \"{known}\", if the user agrees."))
        else:
            add(issue("weak", "location", "empty", f"Ask the user: What location should your {name} profile show?"))

    # preferences
    if "preferences" in snap:
        p = snap.get("preferences")
        if not isinstance(p, dict) or not any(filled(v) and v not in ([], {}) for v in p.values()):
            targets = (ans.get("preferences") or {}).get("target_roles") or []
            if isinstance(targets, str):
                targets = [targets]
            if targets:
                add(issue("weak", "job preferences", f"no job preferences recorded on {name}",
                          f"Ask the user: Would you like to set your {name} job preferences using their verified target roles: " + ", ".join(map(str, targets)) + "."))
            else:
                add(issue("weak", "job preferences", f"no job preferences recorded on {name}",
                          f"Ask the user: Which job titles, locations, and job types should your {name} job preferences list?"))

    # resume
    if "resume_uploaded" in snap and snap.get("resume_uploaded") is not True:
        if snap.get("resume_uploaded") is False:
            add(issue("weak", "resume", f"no resume uploaded to {name}",
                      f"Ask the user: Do you want to upload your resume to {name}? Use only a resume built from verified master-profile facts."))
        else:
            add(issue("weak", "resume", f"could not tell whether a resume is uploaded to {name}",
                      f"Check the resume section of the {name} profile and record resume_uploaded as true or false."))

    # visibility
    if "visibility" in snap:
        v = clean(snap.get("visibility")).lower()
        if v in ("", "unknown", "null"):
            add(issue("weak", "visibility", "visibility not recorded", f"Check the {name} profile visibility settings and record them."))
        elif v in ("private", "hidden", "not visible", "only me"):
            add(issue("weak", "visibility", f"profile is {v}; employers and recruiters may not find it",
                      f"Ask the user: Your {name} profile is {v}. Do you want to make it visible to employers or recruiters?"))
    res["status"] = status_of(res["issues"])
    return res

# ---------------------------------------------------------------- main

def enabled_boards(root, ans):
    plats = ((ans or {}).get("preferences") or {}).get("platforms")
    onb = load(root / "onboarding.json", {})
    accounts = onb.get("accounts") or {}
    notes = []
    if isinstance(plats, list) and plats:
        boards = [b for b in BOARDS if b in plats]
        for b in BOARDS:
            if b not in boards and (accounts.get(b) or {}).get("status") == "connected":
                boards.append(b)
                notes.append(f"{BOARD_NAMES[b]} account is connected but {b} is not in preferences.platforms; checked anyway.")
        if not boards:
            notes.append("No job-board profiles are enabled in preferences.platforms.")
        return boards, notes, {b: "enabled" for b in boards}
    notes.append("preferences.platforms is not set yet; Indeed and LinkedIn are checked by default.")
    return ["indeed", "linkedin"], notes, {}

def render(report):
    lines = [f"Profile completeness check ({report['checked_at']})", f"Overall: {report['overall']}"]
    for n in report["notes"]:
        lines.append("Note: " + n)
    for p in report["profiles"]:
        lines.append("")
        title = "Master profile" if p["profile"] == "master" else BOARD_NAMES[p["profile"]] + " profile"
        extra = f" (snapshot {p['checked_at']})" if p.get("checked_at") else ""
        lines.append(f"{title}: {p['status']}{extra}")
        if p["profile"] == "master" and "verified_skills" in p:
            lines.append("  Verified skills: " + (", ".join(p["verified_skills"]) or "none"))
            if p.get("excluded_skills"):
                lines.append("  Excluded from verified skills: " + ", ".join(f"{x['skill']} ({x['list']})" for x in p["excluded_skills"]))
        s = p.get("skills")
        if s:
            lines.append("  Skills on profile: " + (", ".join(s["board_skills"]) or "none"))
            for k, lab in [("verified_missing_on_board", "Verified skills missing here"), ("board_not_in_master", "Listed here but not in master"),
                           ("never_claim_on_board", "never_claim terms here"), ("needs_confirmation_on_board", "needs_confirmation terms here")]:
                if s[k]:
                    lines.append(f"  {lab}: " + ", ".join(dict.fromkeys(s[k])))
        if not p["issues"]:
            lines.append("  No problems found.")
        for i in p["issues"]:
            lines.append(f"  - [{i['level']}] {i['item']}: {i['problem']}")
            lines.append(f"      Suggestion: {i['suggestion']}")
    qs = report["questions_for_user"]
    if qs:
        lines.append("")
        lines.append(f"Questions to ask the user ({len(qs)}):")
        lines.extend(f"  {n}. {q}" for n, q in enumerate(qs, 1))
    return "\n".join(lines) + "\n"

def main():
    ap = parser(__doc__)
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--platform", action="append", choices=list(BOARDS), help="check only these board profiles")
    ap.add_argument("--stale-days", type=int, default=30, help="flag snapshots older than this many days (default 30)")
    a = ap.parse_args()
    root = root_of(a)
    master, m, ans = check_master(root)
    boards, notes, _ = enabled_boards(root, ans)
    if a.platform:
        boards = [b for b in BOARDS if b in a.platform]
    profiles = [master] + [check_board(root, b, m, ans, master["status"], a.stale_days) for b in boards]
    questions = []
    for p in profiles:
        for i in p["issues"]:
            s = i["suggestion"]
            if s.startswith("Ask the user"):
                q = s[len("Ask the user:"):].strip() if s.startswith("Ask the user:") else s
                label = "Master profile" if p["profile"] == "master" else BOARD_NAMES[p["profile"]]
                questions.append(f"[{label}] {q}")
    overall = "complete" if all(p["status"] == "complete" for p in profiles) else "not complete"
    report = {"checked_at": now(root).isoformat(timespec="seconds"), "root": str(root), "overall": overall,
              "notes": notes, "profiles": profiles, "questions_for_user": list(dict.fromkeys(questions)),
              "snapshot_format": {"path": "<root>/profiles/<platform>.json", "keys": SNAPSHOT_KEYS}}
    if a.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        sys.stdout.write(render(report))
    return 0 if overall == "complete" else 1

if __name__ == "__main__":
    sys.exit(main())
