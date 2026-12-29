#!/usr/bin/env python3
"""Verified skills and skill-crossover matching shared by the scan pipeline and profile_check.py.

Verified skills come from education.skill_years and the Skills section of master_resume.md.
Terms on education.never_claim or education.needs_confirmation (and the matching
master_resume.md sections) are never treated as verified.

A job is a skill crossover when its title matches none of the active categories'
keywords or category_keywords, but its title and description mention at least
min_overlap distinct verified skills (whole-word, case-insensitive).

Configuration, optional, per category in job_configs/<category>.json:
  "skill_crossover": {"enabled": true, "min_overlap": 2}
Defaults: enabled, min_overlap 2. Python standard library only.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

DEFAULT_MIN_OVERLAP = 2
CROSSOVER_PREFIX = "skill crossover:"
PENDING_PREFIX = "skill crossover pending:"
NONE_WORDS = {"none", "n/a", "na", "no", "nothing", "-", ""}

def sections(md):
    """Split master_resume.md into {heading: [lines]} by '## ' headings."""
    out, cur = {}, None
    for ln in (md or "").splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", ln)
        if m and not ln.startswith("###"):
            cur = m.group(1).strip()
            out.setdefault(cur, [])
            continue
        if cur is not None:
            out[cur].append(ln)
    return out

def _todo(s):
    return "{{TODO" in str(s or "")

def _split_items(text):
    text = re.sub(r"\([^)]*\)", " ", str(text or ""))  # drop "(advanced, 3 years)" notes
    parts = re.split(r"\s*[,;|]\s*|\s+\u2022\s+", text)
    return [clean(p).strip(" .") for p in parts if clean(p).strip(" .")]

def resume_skills(md):
    """Skills listed in the Skills section: '- Group: a, b, c' or plain '- a' bullets."""
    body = sections(md).get("Skills", [])
    out = []
    for ln in body:
        s = ln.strip()
        if not s or _todo(s):
            continue
        m = re.match(r"^[-*]\s+(.*)$", s)
        if not m:
            continue
        item = m.group(1)
        if item.strip(" .").lower() in NONE_WORDS:
            continue
        g = re.match(r"^([^:]+):\s*(.*)$", item)
        if g:
            out.extend(_split_items(g.group(2)))
        else:
            out.extend(_split_items(item))
    return out

def _list_section(md, name):
    out = []
    for ln in sections(md).get(name, []):
        s = ln.strip()
        m = re.match(r"^[-*]\s+(.*)$", s)
        if not m or _todo(s):
            continue
        item = clean(m.group(1))
        if item.strip(" .").lower() in NONE_WORDS:
            continue
        out.append(item)
    return out

def _terms(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [x for x in _split_items(v) if x.lower() not in NONE_WORDS]
    if isinstance(v, dict):
        return [str(k) for k in v]
    return [clean(x) for x in v if isinstance(x, (str, int, float)) and clean(x) and clean(x).lower() not in NONE_WORDS]

def claim_lists(root, answers=None):
    """Return (never_claim, needs_confirmation) terms from standard answers and the master resume."""
    root = Path(root)
    if answers is None:
        answers = load(root / "standard_answers.json", {})
    edu = answers.get("education") or {}
    md = (root / "master_resume.md").read_text(encoding="utf-8") if (root / "master_resume.md").exists() else ""
    never = _terms(edu.get("never_claim")) + _list_section(md, "Never Claim")
    needs = _terms(edu.get("needs_confirmation")) + _list_section(md, "Needs Confirmation")
    dedupe = lambda xs: list(dict.fromkeys(x for x in xs if x))
    return dedupe(never), dedupe(needs)

def blocked_by(skill, terms):
    """A claim term blocks a skill when either contains the other as whole words."""
    for t in terms:
        if has(skill, t) or has(t, skill):
            return t
    return None

def skill_sources(root, answers=None):
    """Return dict with verified skills and the excluded ones, for reporting."""
    root = Path(root)
    if answers is None:
        answers = load(root / "standard_answers.json", {})
    edu = answers.get("education") or {}
    md = (root / "master_resume.md").read_text(encoding="utf-8") if (root / "master_resume.md").exists() else ""
    sy = edu.get("skill_years")
    from_years = [clean(k) for k in sy] if isinstance(sy, dict) else _terms(sy)
    from_resume = resume_skills(md)
    never, needs = claim_lists(root, answers)
    verified, excluded = [], []
    seen = set()
    for s in from_years + from_resume:
        if not s or _todo(s) or norm(s) in seen or len(norm(s)) < 1:
            continue
        seen.add(norm(s))
        b = blocked_by(s, never)
        n = blocked_by(s, needs)
        if b:
            excluded.append({"skill": s, "list": "never_claim", "term": b})
        elif n:
            excluded.append({"skill": s, "list": "needs_confirmation", "term": n})
        else:
            verified.append(s)
    return {"verified": verified, "excluded": excluded, "skill_years": from_years,
            "resume_skills": from_resume, "never_claim": never, "needs_confirmation": needs}

def verified_skills(root, answers=None):
    return skill_sources(root, answers)["verified"]

def title_matches(title, cfgs):
    for conf in cfgs.values():
        if first(title, list(conf.get("keywords") or []) + list(conf.get("category_keywords") or [])):
            return True
    return False

def crossover_settings(cfg):
    s = cfg.get("skill_crossover") or {}
    enabled = s.get("enabled", True) is not False
    m = s.get("min_overlap", DEFAULT_MIN_OVERLAP)
    if isinstance(m, bool) or not isinstance(m, (int, float)) or m < 1:
        m = DEFAULT_MIN_OVERLAP
    return enabled, int(m)

def job_text(card):
    parts = [card.get("title") or ""]
    for k in ("description", "requirements", "qualifications", "snippet"):
        v = card.get(k)
        if isinstance(v, list):
            v = "\n".join(str(x) for x in v)
        if v:
            parts.append(strip_html(v) if "<" in str(v) else str(v))
    crit = card.get("criteria")
    if isinstance(crit, list):
        parts.extend(str(x) for x in crit)
    return "\n".join(parts)

def overlap(card, skills):
    text = job_text(card)
    return [s for s in skills if has(text, s)]

def crossover(card, cfg, cfgs, skills):
    """Classify a card.
    Returns dict status in: title_match | crossover | no_overlap | pending | disabled
      crossover: title off-keyword, overlap >= min
      no_overlap: title off-keyword, description present, overlap < min
      pending:    title off-keyword, no description, overlap from title alone < min
    """
    enabled, minimum = crossover_settings(cfg)
    if title_matches(card.get("title") or "", cfgs):
        return {"status": "title_match", "skills": [], "min_overlap": minimum}
    if not enabled:
        return {"status": "disabled", "skills": [], "min_overlap": minimum}
    hits = overlap(card, skills)
    if len(hits) >= minimum:
        st = "crossover"
    elif not clean(card.get("description") or ""):
        st = "pending"
    else:
        st = "no_overlap"
    return {"status": st, "skills": hits, "min_overlap": minimum}

def crossover_reason(hits):
    return f"{CROSSOVER_PREFIX} title does not match configured keywords; overlapping verified skills: " + ", ".join(hits)

def pending_reason(hits):
    found = (" (title mentions: " + ", ".join(hits) + ")") if hits else ""
    return f"{PENDING_PREFIX} title does not match configured keywords and no description was available{found}; fetch the description and recheck"

def is_crossover_decision(d):
    return CROSSOVER_PREFIX in str(d.get("reason") or "") or bool(d.get("skill_crossover"))

def is_pending_decision(d):
    return PENDING_PREFIX in str(d.get("reason") or "")
