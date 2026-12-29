#!/usr/bin/env python3
"""Import answers pasted from the job-search setup form into this workspace.

Usage:
  python3 tools/import_form.py pasted.txt [--root DIR] [--dry-run]
  pbpaste | python3 tools/import_form.py -        (or paste, then Ctrl-D)

The input is the JSON block the form shows (flat keys such as
"identity.legal_first_name", "resume.jobs[0].employer",
"search.categories[0].keywords"). Text around the block, such as a sentence
or a markdown code fence, is ignored. Nested JSON with the same paths is
accepted too.

Only the fields present in the block are merged. Blank values never
overwrite an existing answer. This script never confirms the profile and
never marks accounts as connected.
"""
import argparse, json, os, re, sys
from pathlib import Path

GROUPS = ("identity", "eligibility", "compensation", "location", "availability",
          "history", "education", "disclosures", "privacy", "preferences")

RESUME_SCALARS = {
    "resume.source": None,
    "resume.pasted_text": None,
    "resume.contact.name": "Name",
    "resume.contact.location": "City and region for resume",
    "resume.contact.phone": "Phone",
    "resume.contact.email": "Email",
    "resume.contact.links": "Public links (LinkedIn, portfolio, code hosting, website)",
    "resume.summary": None,
    "resume.no_work_history": None,
    "resume.no_education": None,
    "resume.no_certifications": None,
    "resume.extras.projects": "Projects",
    "resume.extras.volunteer_military_training": "Volunteer work, military service, or training",
    "resume.extras.publications_awards": "Publications, awards, or credits",
    "resume.extras.languages": "Languages",
    "resume.private_information": None,
    "resume.tailoring_preferences": None,
}
RESUME_LISTS = {
    "resume.jobs": ("Work Experience (Canonical)", "Role", [
        ("employer", "Employer"), ("title", "Exact title"), ("location", "Location"),
        ("employment_type", "Employment type"), ("start_date", "Start date"),
        ("end_date", "End date"), ("reason_for_leaving", "Reason for leaving"),
        ("may_contact", "May contact employer or supervisor")]),
    "resume.skills": ("Skills", None, [("group", None), ("skills", None)]),
    "resume.schools": ("Education", "School", [
        ("institution", "Institution"), ("credential", "Credential or coursework"),
        ("field_of_study", "Field of study"), ("location", "Location"),
        ("dates", "Start and end dates"), ("status", "Status")]),
    "resume.certifications": ("Certifications and Licenses", None, [("name", None)]),
}
RESUME_ITEM_FIELDS = {
    "resume.jobs": [f for f, _ in RESUME_LISTS["resume.jobs"][2]] + ["responsibilities", "achievements"],
    "resume.skills": ["group", "skills", "years", "proficiency"],
    "resume.schools": [f for f, _ in RESUME_LISTS["resume.schools"][2]],
    "resume.certifications": ["name", "issuer", "issue_date", "expiration", "status"],
}
CATEGORY_FIELDS = {
    "category": "text", "active": "bool", "keywords": "list", "category_keywords": "list",
    "exclude_keywords": "list", "excluded_companies": "list", "locations": "list",
    "radius_miles": "number", "local_areas": "list", "local_enabled": "bool",
    "onsite_enabled": "bool", "hybrid_enabled": "bool", "remote.enabled": "bool",
    "remote.allowed_regions": "list", "remote.accept_exact_locations": "list",
    "pay_floor.annual": "number", "pay_floor.hourly": "number", "pay_floor.currency": "text",
    "hours_per_year": "number", "below_floor_action": "pay_action",
    "crossing_floor_action": "pay_action", "unlisted_pay_action": "pay_action",
    "min_auto_apply_score": "number", "degree_rule.enabled": "bool",
    "experience_rule.years": "number", "experience_rule.action": "trigger_action",
    "experience_rule.skills_lacking": "list", "dealbreakers": "list",
    "employment_types": "list", "platforms": "platforms", "linkedin_window": "window",
    "scoring_weights_choice": "text",
}
for _t in ("clearance", "license", "medical", "degree", "custom"):
    CATEGORY_FIELDS[f"manual_review_triggers.{_t}.enabled"] = "bool"
    CATEGORY_FIELDS[f"manual_review_triggers.{_t}.action"] = "trigger_action"
    CATEGORY_FIELDS[f"manual_review_triggers.{_t}.terms"] = "list"
for _w in ("skill_match", "pay", "location", "entry_accessibility", "skill_stacking"):
    CATEGORY_FIELDS["scoring_weights." + _w] = "number"

BOARD_KINDS = ("greenhouse", "lever", "ashby", "smartrecruiters", "workday")
ACCOUNT_FIELDS = {"accounts.routines_decision": "text"}
SEARCH_FIELDS = {"search.boards_reviewed": "bool"}
for _b in BOARD_KINDS:
    SEARCH_FIELDS["search.boards." + _b] = "list"

SENSITIVE = re.compile(
    r"\b(password|passcode|one[- ]time code|verification code|social security|\bssn\b|"
    r"national id|bank account|routing number|date of birth|birthdate|birth date)\b", re.I)

TOKEN = re.compile(r"([^.\[\]]+)|\[(\d+)\]")


def parse_path(key):
    parts = []
    pos = 0
    for m in TOKEN.finditer(key):
        if m.start() != pos and key[pos:m.start()] != ".":
            raise ValueError(key)
        parts.append(m.group(1) if m.group(1) is not None else int(m.group(2)))
        pos = m.end()
    if pos != len(key) or not parts:
        raise ValueError(key)
    return parts


def flatten(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(flatten(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
        for i, v in enumerate(obj):
            out.update(flatten(v, f"{prefix}[{i}]"))
    else:
        out[prefix] = obj
    return out


def extract_json(text):
    text = text.strip()
    fence = re.search(r"\`\`\`[a-zA-Z]*\s*\n(.*?)(?:\`\`\`|\Z)", text, re.S)
    candidates = [text]
    if fence:
        candidates.insert(0, fence.group(1).strip())
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    for c in candidates:
        try:
            data = json.loads(c)
            if isinstance(data, dict):
                return data
        except ValueError:
            continue
    raise SystemExit("Could not find a JSON object in the input. Copy the whole block from the form.")


def is_blank(v):
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    return False


def to_number(v):
    if isinstance(v, bool):
        raise ValueError("expected a number")
    if isinstance(v, (int, float)):
        return v
    s = re.sub(r"[,\s$€£]", "", str(v))
    s = s.rstrip("%")
    n = float(s)
    return int(n) if n.is_integer() else n


def to_bool(v):
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("yes", "true", "y", "1"):
        return True
    if s in ("no", "false", "n", "0"):
        return False
    raise ValueError(f"expected yes or no, got {v!r}")


def split_list(v):
    if isinstance(v, list):
        items = v
    else:
        items = re.split(r"[\n;]+", str(v))
        if len(items) == 1 and "," in items[0]:
            items = items[0].split(",")
    out = []
    for x in items:
        x = str(x).strip().lstrip("-*• ").strip() if not isinstance(x, (dict, list)) else x
        if isinstance(x, str) and not x:
            continue
        out.append(x)
    if len(out) == 1 and isinstance(out[0], str) and out[0].lower() in ("none", "n/a", "no", "nothing"):
        return []
    return out


def lines(v):
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip().lstrip("-*• ").strip() for x in str(v).splitlines() if x.strip()]


def convert_standard(path, v, spec, warn):
    t = spec["type"]
    if path == "preferences.platforms" or t == "list":
        items = split_list(v)
        if path == "preferences.platforms":
            allowed = {"indeed", "linkedin", "glassdoor", "ats", "email_alerts"}
            norm = []
            for x in items:
                k = str(x).strip().lower().replace(" ", "_").replace("-", "_")
                k = {"company_career_boards": "ats", "career_boards": "ats", "company_boards": "ats",
                     "job_alerts": "email_alerts", "alerts": "email_alerts"}.get(k, k)
                if k not in allowed:
                    warn.append(f"{path}: unknown platform {x!r} kept as typed")
                norm.append(k)
            items = norm
        return items
    if t == "number":
        return to_number(v)
    if t == "yesno":
        s = str(v).strip().lower() if not isinstance(v, bool) else v
        if isinstance(s, bool):
            return "yes" if s else "no"
        return s if s in ("yes", "no") else str(v).strip()
    if t == "consent":
        s = str(v).strip().lower()
        return {"ask each time": "ask", "ask_each_time": "ask"}.get(s, s)
    if t == "mode":
        s = str(v).strip().lower().replace(" ", "_").replace("-", "_")
        return {"review": "review_each", "approve_each": "review_each", "auto": "auto_apply",
                "automatic": "auto_apply"}.get(s, s)
    if t == "dict":
        if isinstance(v, dict):
            return {k: x for k, x in v.items() if not is_blank(x)}
        raise ValueError("expected an object")
    if t == "list_or_text":
        if isinstance(v, list):
            return split_list(v)
        items = lines(v)
        if len(items) == 1 and "," not in items[0]:
            return items[0]
        return split_list(v) if len(items) == 1 else items
    if t == "text_or_dict":
        return v if isinstance(v, dict) else str(v).strip()
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v).strip()


def convert_category(field, v):
    t = CATEGORY_FIELDS[field]
    if t == "number":
        return to_number(v)
    if t == "bool":
        return to_bool(v)
    if t == "list":
        return split_list(v)
    if t == "platforms":
        return [str(x).lower().replace(" ", "_") for x in split_list(v)]
    s = str(v).strip().lower().replace(" ", "_").replace("-", "_")
    if t == "pay_action":
        return {"review": "manual_review", "manual": "manual_review"}.get(s, s)
    if t == "trigger_action":
        return {"review": "manual_review", "manual": "manual_review"}.get(s, s)
    if t == "window":
        return {"1_day": "r86400", "1": "r86400", "3_days": "r259200", "3": "r259200",
                "7_days": "r604800", "7": "r604800"}.get(s, str(v).strip())
    return str(v).strip()


def set_nested(obj, parts, value):
    cur = obj
    for p in parts[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = value


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")
    return s or "category"


# ---------------- master_resume.md ----------------

def split_sections(md):
    """Return (preamble, [(heading, body_lines)])."""
    lines_ = md.splitlines()
    pre, secs, cur = [], [], None
    for ln in lines_:
        if ln.startswith("## "):
            cur = [ln[3:].strip(), []]
            secs.append(cur)
        elif cur is None:
            pre.append(ln)
        else:
            cur[1].append(ln)
    return pre, secs


def join_sections(pre, secs):
    out = list(pre)
    for h, body in secs:
        out.append("## " + h)
        out.extend(body)
    return "\n".join(out).rstrip("\n") + "\n"


def find_section(secs, name):
    for s in secs:
        if s[0].lower().startswith(name.lower()):
            return s
    s = [name, [""]]
    secs.append(s)
    return s


def is_todo(s):
    return "{{TODO" in s


def set_bullet(sec, label, value):
    body = sec[1]
    pat = re.compile(r"^- " + re.escape(label) + r"\s*:", re.I)
    for i, ln in enumerate(body):
        if pat.match(ln):
            body[i] = f"- {label}: {value}"
            return
    # insert after last non-empty line
    idx = len(body)
    while idx > 0 and not body[idx - 1].strip():
        idx -= 1
    body.insert(idx, f"- {label}: {value}")


def set_prose(sec, value):
    body = sec[1]
    kept = [ln for ln in body if ln.strip() and not is_todo(ln) and not ln.startswith("If the user has no")]
    new = [""] + str(value).strip().splitlines()
    sec[1] = new + ([""] if not kept else []) 
    if kept and kept != str(value).strip().splitlines():
        pass
    sec[1] = [""] + str(value).strip().splitlines() + [""]


def set_list_section(sec, items, intro_keep=True):
    body = sec[1]
    intro = [ln for ln in body if ln.strip() and not ln.startswith("- ") and not is_todo(ln)]
    sec[1] = [""] + intro + [f"- {x}" for x in items] + [""]


def parse_blocks(body, prefix):
    """Split a section body into (lead_lines, [(title, lines)])."""
    lead, blocks, cur = [], [], None
    for ln in body:
        if ln.startswith("### "):
            cur = [ln[4:].strip(), []]
            blocks.append(cur)
        elif cur is None:
            lead.append(ln)
        else:
            cur[1].append(ln)
    return lead, blocks


def block_is_placeholder(lines_):
    text = "\n".join(lines_)
    return is_todo(text) or not text.strip()


def render_job(i, job):
    out = [f"### Role {i + 1}"]
    for f, label in RESUME_LISTS["resume.jobs"][2]:
        out.append(f"- {label}: {job.get(f) or '{{TODO}}'}")
    out.append("- Verified responsibilities and achievements:")
    bullets = []
    for f in ("responsibilities", "achievements"):
        bullets += lines(job.get(f, ""))
    out += [f"  - {b}" for b in bullets] or ["  - {{TODO}}"]
    return out


def render_school(i, s):
    out = [f"### School {i + 1}"]
    for f, label in RESUME_LISTS["resume.schools"][2]:
        out.append(f"- {label}: {s.get(f) or '{{TODO}}'}")
    return out


def render_skill(s):
    group = s.get("group") or "Skills"
    detail = s.get("skills") or ""
    extra = []
    if s.get("proficiency"):
        extra.append(str(s["proficiency"]))
    if s.get("years") not in (None, ""):
        extra.append(f"{s['years']} years")
    if extra:
        detail = f"{detail} ({', '.join(extra)})" if detail else ", ".join(extra)
    return f"- {group}: {detail or '{{TODO}}'}"


def render_cert(c):
    parts = [c.get("name") or "{{TODO}}"]
    for f, lab in (("issuer", "issuer"), ("issue_date", "issued"), ("expiration", "expires"), ("status", "status")):
        if c.get(f):
            parts.append(f"{lab}: {c[f]}")
    return "- " + "; ".join(str(p) for p in parts)


def parse_existing_jobs(blocks):
    jobs = []
    labels = {label.lower(): f for f, label in RESUME_LISTS["resume.jobs"][2]}
    for title, bl in blocks:
        if block_is_placeholder(bl) and is_todo(title):
            continue
        job, in_resp = {}, False
        resp = []
        for ln in bl:
            m = re.match(r"^- ([^:]+):\s*(.*)$", ln)
            if m and m.group(1).strip().lower() in labels:
                job[labels[m.group(1).strip().lower()]] = m.group(2).strip()
                in_resp = False
            elif m and m.group(1).strip().lower().startswith("verified responsibilities"):
                in_resp = True
            elif in_resp and ln.strip().startswith("- "):
                resp.append(ln.strip()[2:].strip())
        if resp and not all(is_todo(r) for r in resp):
            job["responsibilities"] = "\n".join(resp)
        jobs.append(job)
    return jobs


def parse_existing_schools(sec):
    body = sec[1]
    lead, blocks = parse_blocks(body, "School")
    labels = {label.lower(): f for f, label in RESUME_LISTS["resume.schools"][2]}
    schools = []
    sources = [b[1] for b in blocks] if blocks else [body]
    for bl in sources:
        if block_is_placeholder(bl):
            continue
        s = {}
        for ln in bl:
            m = re.match(r"^- ([^:]+):\s*(.*)$", ln)
            if m and m.group(1).strip().lower() in labels:
                s[labels[m.group(1).strip().lower()]] = m.group(2).strip()
        if s:
            schools.append(s)
    return schools


def merge_items(existing, incoming):
    """incoming: dict index -> dict of fields. Merge by position."""
    out = [dict(x) for x in existing]
    for i in sorted(incoming):
        while len(out) <= i:
            out.append({})
        for k, v in incoming[i].items():
            if not is_blank(v):
                out[i][k] = v
    return out


def update_resume(md, scalars, lists, notes, answers):
    pre, secs = split_sections(md)

    contact = find_section(secs, "Contact")
    for key, label in RESUME_SCALARS.items():
        if label and key in scalars:
            set_bullet(contact, label, scalars[key])

    if "resume.summary" in scalars:
        set_prose(find_section(secs, "Professional Summary"), scalars["resume.summary"])

    # Jobs
    work = find_section(secs, "Work Experience")
    no_jobs = str(scalars.get("resume.no_work_history", "")).lower() == "yes"
    if "resume.jobs" in lists or no_jobs:
        lead, blocks = parse_blocks(work[1], "Role")
        existing = parse_existing_jobs(blocks)
        jobs = merge_items(existing, lists.get("resume.jobs", {}))
        if no_jobs and not lists.get("resume.jobs"):
            work[1] = ["", "No work experience.", ""]
        elif jobs:
            body = [""]
            for i, j in enumerate(jobs):
                body += render_job(i, j) + [""]
            work[1] = body

    if "resume.skills" in lists:
        sk = find_section(secs, "Skills")
        existing = []
        for ln in sk[1]:
            m = re.match(r"^- ([^:]+):\s*(.*)$", ln)
            if m and not is_todo(ln):
                existing.append({"group": m.group(1).strip(), "skills": m.group(2).strip()})
        items = merge_items(existing, lists["resume.skills"])
        sk[1] = [""] + [render_skill(s) for s in items] + [""]

    no_edu = str(scalars.get("resume.no_education", "")).lower() == "yes"
    if "resume.schools" in lists or no_edu:
        ed = find_section(secs, "Education")
        schools = merge_items(parse_existing_schools(ed), lists.get("resume.schools", {}))
        if no_edu and not lists.get("resume.schools"):
            ed[1] = ["", "None.", ""]
        elif schools:
            body = [""]
            for i, s in enumerate(schools):
                body += render_school(i, s) + [""]
            ed[1] = body

    no_cert = str(scalars.get("resume.no_certifications", "")).lower() == "yes"
    if "resume.certifications" in lists or no_cert:
        ce = find_section(secs, "Certifications and Licenses")
        existing = []
        for ln in ce[1]:
            if ln.startswith("- ") and not is_todo(ln) and ln.strip() != "- None":
                existing.append({"name": ln[2:].strip()})
        certs = merge_items(existing, lists.get("resume.certifications", {}))
        if no_cert and not lists.get("resume.certifications"):
            ce[1] = ["", "- None", ""]
        elif certs:
            ce[1] = [""] + [render_cert(c) for c in certs] + [""]

    extras = [(k, lab) for k, lab in RESUME_SCALARS.items() if k.startswith("resume.extras.") and k in scalars]
    if extras:
        ex = find_section(secs, "Verified Extras")
        for k, lab in extras:
            set_bullet(ex, lab, scalars[k])

    if "resume.private_information" in scalars:
        set_list_section(find_section(secs, "Private Information"), lines(scalars["resume.private_information"]))
    if "resume.tailoring_preferences" in scalars:
        set_prose(find_section(secs, "Tailoring Preferences"), scalars["resume.tailoring_preferences"])

    # Mirror never_claim / needs_confirmation from standard answers.
    edu = answers.get("education") or {}
    for field, heading in (("never_claim", "Never Claim"), ("needs_confirmation", "Needs Confirmation")):
        v = edu.get(field)
        if isinstance(v, list):
            set_list_section(find_section(secs, heading), [str(x) for x in v] or ["None"])

    if "resume.pasted_text" in scalars:
        notes.append("resume.pasted_text was saved to inbox/pasted_resume.txt; review it with the user and copy confirmed facts into master_resume.md")
    if "resume.source" in scalars:
        notes.append(f"resume.source recorded as: {scalars['resume.source']}")
    return join_sections(pre, secs)


# ---------------- main ----------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="file with the pasted block, or - for stdin")
    ap.add_argument("--root", default=None, help="workspace root (default: the folder above this tools/ folder)")
    ap.add_argument("--dry-run", action="store_true", help="show what would change without writing")
    a = ap.parse_args()

    root = Path(a.root).expanduser().resolve() if a.root else Path(__file__).resolve().parent.parent
    text = sys.stdin.read() if a.input == "-" else Path(a.input).read_text(encoding="utf-8")
    data = extract_json(text)
    flat = flatten(data)

    schema_path = root / "tools" / "answer_schema.json"
    if not schema_path.exists():
        schema_path = root / "reference" / "answer_schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    answers_path = root / "standard_answers.json"
    answers = json.loads(answers_path.read_text(encoding="utf-8"))
    changed, skipped, unknown, warnings = [], [], [], []
    touched_files = set()

    resume_scalars, resume_lists = {}, {}
    categories = {}
    boards = {}
    onboarding_updates = {}
    links, eeo, skill_years = {}, {}, {}
    links_none = eeo_decline = False
    additional = []

    for key, v in flat.items():
        key = key.strip()
        # Accept the earlier card name for the official employer-account email field.
        if key == "accounts.employer_account_email":
            key = "preferences.employer_account_email"
        try:
            parts = parse_path(key)
        except ValueError:
            unknown.append(key)
            continue
        head = parts[0]

        # dict-valued standard fields arrive flattened
        if key.startswith("identity.links.") and len(parts) == 3:
            if not is_blank(v):
                links[parts[2]] = str(v).strip()
            continue
        if key.startswith("privacy.eeo.") and len(parts) == 3:
            if not is_blank(v):
                eeo[parts[2]] = str(v).strip()
            continue
        if key.startswith("education.skill_years.") and len(parts) == 3:
            if not is_blank(v):
                try:
                    skill_years[parts[2]] = to_number(v)
                except ValueError:
                    warnings.append(f"{key}: {v!r} is not a number; skipped")
            continue

        empty_list_answer = isinstance(v, list) and not v and schema.get(key, {}).get("type") in ("list", "list_or_text")
        if not empty_list_answer and (is_blank(v) or (isinstance(v, (list, dict)) and not v and key not in ("identity.links", "privacy.eeo"))):
            if not (key in ("identity.links", "privacy.eeo") and isinstance(v, (dict, str))):
                skipped.append(key)
                continue

        if key == "identity.links" and isinstance(v, str) and v.strip().lower() in ("none", "{}"):
            links_none = True
            continue
        if key == "privacy.eeo" and isinstance(v, str) and v.strip().lower() == "decline":
            eeo_decline = True
            continue

        if key in schema:
            g, f = key.split(".")
            if key == "preferences.employer_account_email":
                if not isinstance(v, str) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", v.strip()):
                    warnings.append(f"{key}: expected an email address; skipped")
                    continue
            try:
                val = convert_standard(key, v, schema[key], warnings)
            except ValueError as e:
                warnings.append(f"{key}: {e}; skipped")
                continue
            if isinstance(val, str) and SENSITIVE.search(val) and re.search(r"\d{3}", val):
                warnings.append(f"{key}: looks like it may contain a password, code, ID, bank detail, or birthdate; skipped")
                continue
            answers.setdefault(g, {})[f] = val
            changed.append(key)
            touched_files.add(answers_path)
            continue

        if key in RESUME_SCALARS:
            resume_scalars[key] = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
            changed.append(key)
            continue

        m = re.match(r"^(resume\.(?:jobs|skills|schools|certifications))\[(\d+)\]\.(\w+)$", key)
        if m and m.group(3) in RESUME_ITEM_FIELDS[m.group(1)]:
            resume_lists.setdefault(m.group(1), {}).setdefault(int(m.group(2)), {})[m.group(3)] = v
            changed.append(key)
            continue

        m = re.match(r"^search\.categories\[(\d+)\]\.(.+)$", key)
        if m and m.group(2) in CATEGORY_FIELDS:
            try:
                categories.setdefault(int(m.group(1)), {})[m.group(2)] = convert_category(m.group(2), v)
            except ValueError as e:
                warnings.append(f"{key}: {e}; skipped")
                continue
            changed.append(key)
            continue

        if key in SEARCH_FIELDS:
            if key == "search.boards_reviewed":
                try:
                    if isinstance(v, str) and v.strip().lower() in ("none", "no company boards for now"):
                        onboarding_updates["boards_reviewed"] = True
                    else:
                        onboarding_updates["boards_reviewed"] = to_bool(v)
                except ValueError as e:
                    warnings.append(f"{key}: {e}; skipped")
                    continue
            else:
                boards[key.split(".")[-1]] = v
            changed.append(key)
            continue

        if key in ACCOUNT_FIELDS:
            onboarding_updates[key.split(".")[1]] = str(v).strip()
            changed.append(key)
            continue

        m = re.match(r"^additional_answers\[(\d+)\]\.(question|answer|reusable)$", key)
        if m:
            while len(additional) <= int(m.group(1)):
                additional.append({})
            additional[int(m.group(1))][m.group(2)] = v
            changed.append(key)
            continue

        unknown.append(key)

    if links or links_none:
        cur = answers.setdefault("identity", {}).get("links")
        if links:
            merged = dict(cur) if isinstance(cur, dict) else {}
            merged.update(links)
            answers["identity"]["links"] = merged
        else:
            answers["identity"]["links"] = cur if isinstance(cur, dict) and cur else {}
        changed.append("identity.links")
        touched_files.add(answers_path)
    if skill_years:
        cur = answers.setdefault("education", {}).get("skill_years")
        merged = dict(cur) if isinstance(cur, dict) else {}
        merged.update(skill_years)
        answers["education"]["skill_years"] = merged
        changed.append("education.skill_years")
        touched_files.add(answers_path)
    if eeo or eeo_decline:
        cur = answers.setdefault("privacy", {}).get("eeo")
        if eeo:
            merged = dict(cur) if isinstance(cur, dict) else {}
            merged.update(eeo)
            answers["privacy"]["eeo"] = merged
        elif not isinstance(cur, dict) or not cur:
            answers["privacy"]["eeo"] = "decline"
        changed.append("privacy.eeo")
        touched_files.add(answers_path)
    extra = [x for x in additional if x.get("question") and x.get("answer")]
    if extra:
        cur = answers.setdefault("additional_answers", [])
        for x in extra:
            item = {"question": str(x["question"]).strip(), "answer": str(x["answer"]).strip(),
                    "reusable": to_bool(x.get("reusable", True)) if str(x.get("reusable", "")).strip() else True}
            if item not in cur:
                cur.append(item)
        changed.append("additional_answers")
        touched_files.add(answers_path)

    writes = {}
    if answers_path in touched_files:
        writes[answers_path] = json.dumps(answers, indent=2, ensure_ascii=False) + "\n"

    # master resume
    notes = []
    resume_path = root / "master_resume.md"
    if resume_scalars or resume_lists or "education.never_claim" in changed or "education.needs_confirmation" in changed:
        onb_now = json.loads((root / "onboarding.json").read_text(encoding="utf-8")) if (root / "onboarding.json").exists() else {}
        if onb_now.get("profile_confirmed") is True and (resume_scalars or resume_lists):
            warnings.append("master_resume.md is confirmed; resume answers were not written. Ask the user before correcting it.")
        elif resume_path.exists():
            md = resume_path.read_text(encoding="utf-8")
            new_md = update_resume(md, resume_scalars, resume_lists, notes, answers)
            if new_md != md:
                writes[resume_path] = new_md
        if "resume.pasted_text" in resume_scalars:
            writes[root / "inbox" / "pasted_resume.txt"] = str(resume_scalars["resume.pasted_text"]).strip() + "\n"
        if "resume.source" in resume_scalars:
            onboarding_updates["resume_source"] = str(resume_scalars["resume.source"]).strip()

    # categories
    if categories:
        cfg_dir = root / "job_configs"
        template_path = root / "reference" / "job_config_template.json"
        existing = {}
        for p in sorted(cfg_dir.glob("*.json")):
            try:
                existing[p] = json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                warnings.append(f"{p.name}: invalid JSON; ignored")
        comp = answers.get("compensation") or {}
        loc = answers.get("location") or {}
        pref = answers.get("preferences") or {}
        for idx in sorted(categories):
            fields = categories[idx]
            name = fields.get("category")
            target = None
            if name:
                for p, c in existing.items():
                    if str(c.get("category", "")).lower() == str(name).lower() or p.stem == slug(name):
                        target = p
                        break
            else:
                ordered = sorted(existing)
                if idx < len(ordered):
                    target = ordered[idx]
            if target is None:
                target = cfg_dir / f"{slug(name or f'category_{idx + 1}')}.json"
                if template_path.exists():
                    cfg = json.loads(template_path.read_text(encoding="utf-8"))
                else:
                    cfg = {"category": name or f"category_{idx + 1}"}
                cfg["category"] = name or ("general" if target.stem == "general" else target.stem)
                # copy global pay and location settings unless the category sets its own
                pf = cfg.setdefault("pay_floor", {})
                for src, dst in (("floor_annual", "annual"), ("floor_hourly", "hourly"), ("currency", "currency")):
                    if comp.get(src) is not None:
                        pf[dst] = comp[src]
                if comp.get("hours_per_year") is not None:
                    cfg["hours_per_year"] = comp["hours_per_year"]
                if loc.get("local_radius_miles") is not None:
                    cfg["radius_miles"] = loc["local_radius_miles"]
                if isinstance(loc.get("local_areas"), list):
                    cfg["local_areas"] = loc["local_areas"]
                if isinstance(loc.get("remote_regions"), list):
                    cfg.setdefault("remote", {})["allowed_regions"] = loc["remote_regions"]
                if isinstance(pref.get("platforms"), list) and pref["platforms"]:
                    cfg["platforms"] = pref["platforms"]
                existing[target] = cfg
            cfg = existing[target]
            choice = fields.pop("scoring_weights_choice", None)
            for f, val in fields.items():
                set_nested(cfg, f.split("."), val)
            if choice and str(choice).lower().startswith("default") and template_path.exists():
                cfg["scoring_weights"] = json.loads(template_path.read_text(encoding="utf-8"))["scoring_weights"]
            if any(k.startswith("manual_review_triggers.custom.") for k in fields) and "manual_review_triggers.custom.enabled" not in fields:
                if cfg["manual_review_triggers"]["custom"].get("terms"):
                    cfg["manual_review_triggers"]["custom"]["enabled"] = True
            existing[target] = cfg
        for p, cfg in existing.items():
            new = json.dumps(cfg, indent=2, ensure_ascii=False) + "\n"
            if not p.exists() or p.read_text(encoding="utf-8") != new:
                writes[p] = new

    # boards
    if boards:
        bp = root / "boards.json"
        b = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {"live": {}}
        live = b.setdefault("live", {})
        for kind, v in boards.items():
            items = lines(v) if not isinstance(v, list) else v
            if len(items) == 1 and str(items[0]).lower() == "none":
                items = []
            if kind == "workday":
                parsed = []
                for it in items:
                    if isinstance(it, list):
                        parsed.append(it)
                        continue
                    bits = [x.strip() for x in re.split(r"\s*[|,]\s*|\s+", str(it)) if x.strip()]
                    if len(bits) == 3:
                        parsed.append(bits)
                    else:
                        warnings.append(f"search.boards.workday: {it!r} is not 'host, tenant, site'; skipped")
                items = parsed
            cur = live.get(kind) if isinstance(live.get(kind), list) else []
            for it in items:
                if it not in cur:
                    cur.append(it)
            live[kind] = cur
        writes[bp] = json.dumps(b, indent=2, ensure_ascii=False) + "\n"

    # onboarding
    if onboarding_updates:
        op = root / "onboarding.json"
        o = json.loads(op.read_text(encoding="utf-8")) if op.exists() else {}
        for k, val in onboarding_updates.items():
            o[k] = val
        writes[op] = json.dumps(o, indent=2, ensure_ascii=False) + "\n"

    if not a.dry_run:
        for p, content in writes.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text(content, encoding="utf-8")
            os.replace(tmp, p)

    print(("DRY RUN: " if a.dry_run else "") + f"merged {len(set(changed))} answered fields")
    for p in writes:
        print("  updated " + str(p.relative_to(root)))
    if skipped:
        print(f"  ignored {len(skipped)} blank fields")
    for k in unknown:
        print(f"  unknown key skipped: {k}")
    for w in warnings + notes:
        print("  note: " + w)
    print("Profile confirmation was not changed. Run validate_setup.py --before-confirmation to see what is still missing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
