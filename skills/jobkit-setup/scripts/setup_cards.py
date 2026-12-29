#!/usr/bin/env python3
"""Drive the setup question cards (tools/setup_cards.json). Standard library only.

  python3 tools/setup_cards.py next [--root DIR]
      Print the next unanswered card. kind "card" is printed as JSON, ready for
      SendQuestion (title, questions with prompt/options/allowCustom/multiSelect).
      kind "chat" is printed as a short numbered list of prompts to ask in chat
      (add --json to get the JSON form instead). The pending card is recorded
      in <root>/inbox/setup_cards_state.json.
      Resume questions whose facts are already in master_resume.md (for example
      from an uploaded resume) are skipped, even when the resume uses its own
      layout rather than the template's labeled lines.
  python3 tools/setup_cards.py apply <file|-> [--root DIR] [--dry-run]
      Parse the reply to the pending card and save it through import_form.py.
      Prefixed values ("<key>=<value>") are mapped by key; other text is mapped
      by question order. If the mapping is ambiguous nothing is written.
      For chat groups, numbered answers ("1. Acme", "2) ...") map to the numbered
      prompts, and when only one question is pending a single free reply is
      taken as its answer.
  python3 tools/setup_cards.py status [--root DIR]
      Show how many cards and required fields remain.
  python3 tools/setup_cards.py reset [--root DIR]
      Forget skipped questions and repeat decisions (saved answers stay).

Skipped questions are not asked again by "next"; "status" still counts them.
Answers typed in chat and saved to the workspace count as answered.
"""
import argparse, json, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE_NAME = "setup_cards_state.json"

STANDARD_GROUPS = ("identity", "eligibility", "compensation", "location", "availability",
                   "history", "education", "disclosures", "privacy", "preferences")
RESUME_LABELS = {
    "resume.contact.name": ("Contact", "Name"),
    "resume.contact.location": ("Contact", "City and region for resume"),
    "resume.contact.phone": ("Contact", "Phone"),
    "resume.contact.email": ("Contact", "Email"),
    "resume.contact.links": ("Contact", "Public links"),
    "resume.extras.projects": ("Verified Extras", "Projects"),
    "resume.extras.volunteer_military_training": ("Verified Extras", "Volunteer work"),
    "resume.extras.publications_awards": ("Verified Extras", "Publications"),
    "resume.extras.languages": ("Verified Extras", "Languages"),
}
RESUME_PROSE = {
    "resume.summary": "Professional Summary",
    "resume.private_information": "Private Information",
    "resume.tailoring_preferences": "Tailoring Preferences",
}
JOB_LABELS = {"employer": "Employer", "title": "Exact title", "location": "Location",
              "employment_type": "Employment type", "start_date": "Start date", "end_date": "End date",
              "reason_for_leaving": "Reason for leaving", "may_contact": "May contact employer or supervisor"}
SCHOOL_LABELS = {"institution": "Institution", "credential": "Credential or coursework",
                 "field_of_study": "Field of study", "location": "Location",
                 "dates": "Start and end dates", "status": "Status"}
CATEGORY_DEFAULTS = {
    "below_floor_action": "skip", "crossing_floor_action": "manual_review", "unlisted_pay_action": "allow",
    "min_auto_apply_score": 7, "experience_rule.years": 3, "experience_rule.action": "manual_review",
    "linkedin_window": "r86400", "active": True,
}
for _t in ("clearance", "license", "medical", "degree"):
    CATEGORY_DEFAULTS[f"manual_review_triggers.{_t}.enabled"] = True
    CATEGORY_DEFAULTS[f"manual_review_triggers.{_t}.action"] = "manual_review"
CATEGORY_DEFAULTS["manual_review_triggers.custom.enabled"] = False
CATEGORY_DEFAULTS["manual_review_triggers.custom.action"] = "manual_review"

# Asked positively on the cards; stored value "yes" means "none to list".
POSITIVE_NONE_KEYS = ("resume.no_work_history", "resume.no_education", "resume.no_certifications")

LINK_SITES = [("linkedin", "linkedin."), ("github", "github."), ("gitlab", "gitlab."), ("behance", "behance."),
              ("dribbble", "dribbble."), ("youtube", "youtube."), ("vimeo", "vimeo.")]


def load_json(p, default=None):
    p = Path(p)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def filled(v):
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip()) and "{{TODO" not in v
    if isinstance(v, (list, dict)):
        return True  # an empty list or object is an explicit "none"
    return True


def sections(md):
    out, cur = {}, None
    for ln in md.splitlines():
        if ln.startswith("## "):
            cur = ln[3:].strip()
            out[cur] = []
        elif cur is not None:
            out[cur].append(ln)
    return out


def section(secs, prefix):
    for h, body in secs.items():
        if h.lower().startswith(prefix.lower()):
            return body
    return []


def bullet(body, label):
    for ln in body:
        m = re.match(r"^- ([^:]+):\s*(.*)$", ln)
        if m and m.group(1).strip().lower().startswith(label.lower()):
            return m.group(2).strip()
    return None


class Workspace:
    def __init__(self, root):
        self.root = Path(root)
        self.answers = load_json(self.root / "standard_answers.json", {}) or {}
        self.onb = load_json(self.root / "onboarding.json", {}) or {}
        self.boards = load_json(self.root / "boards.json", {}) or {}
        self.md = (self.root / "master_resume.md").read_text(encoding="utf-8") if (self.root / "master_resume.md").exists() else ""
        self.secs = sections(self.md)
        self.configs = []
        for p in sorted((self.root / "job_configs").glob("*.json")):
            try:
                self.configs.append(load_json(p))
            except ValueError:
                pass
        self.schema = load_json(HERE / "answer_schema.json", {}) or {}

    # ---- resume repeatables ----
    def jobs(self):
        body = section(self.secs, "Work Experience")
        if any(ln.strip().lower().startswith("no work experience") for ln in body):
            return "none"
        jobs = []
        for title, lines_ in blocks_of(body):
            cur, in_resp, labeled = {"_resp": []}, False, False
            for ln in lines_:
                m = re.match(r"^- ([^:]+):\s*(.*)$", ln)
                if m and m.group(1).lower().startswith("verified responsibilities"):
                    in_resp = True
                    labeled = True
                elif m:
                    in_resp = False
                    for f, lab in JOB_LABELS.items():
                        if m.group(1).strip().lower() == lab.lower():
                            cur[f] = m.group(2).strip()
                            labeled = True
                elif in_resp and ln.strip().startswith("- "):
                    cur["_resp"].append(ln.strip()[2:].strip())
            has_fields = any(filled(v) for k, v in cur.items() if k != "_resp") or any(filled(x) for x in cur["_resp"])
            if has_fields:
                jobs.append(cur)
            elif not labeled and (filled(title) or content_lines(lines_)):
                # free-form entry from an uploaded resume: its facts are in the resume text
                cur["_freeform"] = True
                jobs.append(cur)
        if not jobs and not blocks_of(body):
            # jobs written without ### headings, as plain bullets or paragraphs
            loose = [t for t in content_lines(body) if not re.match(r"^- (employer|exact title):\s*$", t.lower())]
            labeled_loose = any(re.match(r"^- ([^:]+):", t) and any(m.group(1).strip().lower() == lab.lower()
                                for lab in JOB_LABELS.values()) for t in loose for m in [re.match(r"^- ([^:]+):", t)])
            if loose and not labeled_loose:
                jobs.append({"_resp": [], "_freeform": True})
        return jobs

    def schools(self):
        body = section(self.secs, "Education")
        if any(ln.strip().lower() in ("none", "none.") for ln in body):
            return "none"
        blocks, cur, titled = [], None, False
        for ln in body:
            if ln.startswith("### "):
                cur = {"_title": ln[4:].strip(), "_lines": []}
                blocks.append(cur)
                titled = True
            elif cur is None and ln.startswith("- "):
                if not blocks:
                    blocks.append({"_lines": []})
                cur = blocks[-1]
            if cur is not None:
                if not ln.startswith("### "):
                    cur["_lines"].append(ln)
                m = re.match(r"^- ([^:]+):\s*(.*)$", ln)
                if m:
                    for f, lab in SCHOOL_LABELS.items():
                        if m.group(1).strip().lower() == lab.lower():
                            cur[f] = m.group(2).strip()
        out = []
        for b in blocks:
            fields = {k: v for k, v in b.items() if not k.startswith("_")}
            if any(filled(v) for v in fields.values()):
                out.append(fields)
            elif (filled(b.get("_title")) and "{{TODO" not in b.get("_title", "")) or content_lines(b["_lines"]):
                fields["_freeform"] = True
                if not titled and not content_lines(b["_lines"]):
                    continue
                out.append(fields)
        return out

    def skills(self):
        body = section(self.secs, "Skills")
        out = []
        for ln in body:
            m = re.match(r"^- ([^:]+):\s*(.*)$", ln)
            if m and filled(ln):
                out.append({"group": m.group(1).strip(), "skills": m.group(2).strip()})
        if not out and any(ln.strip().lower() in ("none", "none.") for ln in body):
            return "none"
        return out

    def certs(self):
        body = section(self.secs, "Certifications and Licenses")
        out = []
        for ln in body:
            if ln.startswith("- ") and filled(ln):
                if ln[2:].strip().lower() in ("none", "none."):
                    return "none"
                out.append({"name": ln[2:].strip()})
        return out


def content_lines(lines_):
    """Lines of a resume section that carry real content (not blanks, notes, labels, or placeholders)."""
    out = []
    labels = {x.lower() for x in list(JOB_LABELS.values()) + list(SCHOOL_LABELS.values())}
    labels.add("verified responsibilities and achievements")
    for ln in lines_:
        t = ln.strip()
        if not t or "{{TODO" in t or t.startswith(">"):
            continue
        m = re.match(r"^- ([^:]+):\s*(.*)$", t)
        if m and m.group(1).strip().lower() in labels and not filled(m.group(2)):
            continue  # an empty template label
        if t.lower().rstrip(":") in ("- " + x for x in labels) or t.lower() in ("- verified responsibilities and achievements:",):
            continue
        if t.lower().startswith("if the user has no work experience"):
            continue
        out.append(t)
    return out


def blocks_of(body):
    """Split a section into ### blocks: list of (title, lines). Lines before the first ### are ignored."""
    blocks, cur = [], None
    for ln in body:
        if ln.startswith("### "):
            cur = (ln[4:].strip(), [])
            blocks.append(cur)
        elif cur is not None:
            cur[1].append(ln)
    return blocks


def get_nested(obj, dotted):
    cur = obj
    for p in dotted.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(p)
    return cur


def category_started(c):
    if c.get("keywords"):
        return True
    for k, d in CATEGORY_DEFAULTS.items():
        v = get_nested(c, k)
        if v is not None and v != d and not (isinstance(v, list) and not v):
            return True
    for k in ("locations", "local_areas", "dealbreakers", "employment_types", "platforms", "category_keywords"):
        if c.get(k):
            return True
    for k in ("local_enabled", "onsite_enabled", "hybrid_enabled"):
        if isinstance(c.get(k), bool):
            return True
    if isinstance((c.get("remote") or {}).get("enabled"), bool):
        return True
    return False


class Engine:
    def __init__(self, root):
        self.root = Path(root)
        self.cards = load_json(HERE / "setup_cards.json")["cards"]
        self.state_path = self.root / "inbox" / STATE_NAME
        self.state = load_json(self.state_path, None) or {}
        self.state.setdefault("skipped", [])
        self.state.setdefault("repeat", {})
        self.state.setdefault("answered", [])
        self.state.setdefault("pending", None)
        self.ws = Workspace(self.root)

    def save_state(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # ---------- answered ----------
    def answered(self, key):
        if key in self.state["answered"]:
            return True
        ws = self.ws
        m = re.match(r"^(resume\.(jobs|skills|schools|certifications))\[(\d+)\]\.(\w+)$", key)
        if m:
            items = {"jobs": ws.jobs, "skills": ws.skills, "schools": ws.schools, "certifications": ws.certs}[m.group(2)]()
            if items == "none":
                return True
            i, f = int(m.group(3)), m.group(4)
            if i >= len(items):
                return False
            it = items[i]
            if it.get("_freeform"):
                # entry copied from an uploaded resume in its own layout: its facts are already there
                return True
            if m.group(2) == "jobs" and f in ("responsibilities", "achievements"):
                # both share one bullet list; answered once the list has content
                return any(filled(x) for x in it.get("_resp", []))
            if m.group(2) == "certifications" and f != "name":
                line = it.get("name", "")
                lab = {"issuer": "issuer", "issue_date": "issued", "expiration": "expires", "status": "status"}[f]
                if (lab + ":") in line:
                    return True
                # a one-line certification from an uploaded resume ("Name, Issuer, 2021") carries its details
                return "," in line or ";" in line or "|" in line or " - " in line
            if m.group(2) == "skills" and f in ("years", "proficiency"):
                return True
            return filled(it.get(f))
        m = re.match(r"^search\.categories\[(\d+)\]\.(.+)$", key)
        if m:
            i, f = int(m.group(1)), m.group(2)
            started = [c for c in ws.configs if category_started(c)]
            if i >= len(started):
                return False
            c = started[i]
            if f == "scoring_weights_choice":
                return False
            v = get_nested(c, f)
            if f in CATEGORY_DEFAULTS:
                return v is not None and v != CATEGORY_DEFAULTS[f]
            if isinstance(v, bool):
                return True
            return filled(v) and v != []
        if key == "resume.source":
            return filled(ws.onb.get("resume_source")) or self.resume_present()
        if key == "resume.pasted_text":
            return (self.root / "inbox" / "pasted_resume.txt").exists() or self.resume_present()
        if key == "resume.no_work_history":
            return ws.jobs() == "none" or bool(ws.jobs())
        if key == "resume.no_education":
            return ws.schools() == "none" or bool(ws.schools())
        if key == "resume.no_certifications":
            return ws.certs() == "none" or bool(ws.certs())
        if key in RESUME_LABELS:
            sec, lab = RESUME_LABELS[key]
            return filled(bullet(section(ws.secs, sec), lab))
        if key in RESUME_PROSE:
            body = [ln for ln in section(ws.secs, RESUME_PROSE[key]) if ln.strip() and not ln.startswith("The following")
                    and not ln.startswith("Do not use")]
            return bool(body) and all(filled(ln) for ln in body)
        if key.startswith("identity.links"):
            return filled((ws.answers.get("identity") or {}).get("links"))
        if key == "privacy.eeo" or key.startswith("privacy.eeo."):
            return filled((ws.answers.get("privacy") or {}).get("eeo"))
        if key.startswith("education.skill_years"):
            return filled((ws.answers.get("education") or {}).get("skill_years"))
        if key == "preferences.employer_account_email":
            return filled((ws.answers.get("preferences") or {}).get("employer_account_email")) or filled(ws.onb.get("employer_account_email"))
        if key in ws.schema:
            g, f = key.split(".")
            return filled((ws.answers.get(g) or {}).get(f))
        if key.startswith("search.boards."):
            live = ws.boards.get("live") or {}
            return bool(live.get(key.split(".")[-1])) or ws.onb.get("boards_reviewed") is True
        if key == "search.boards_reviewed":
            return ws.onb.get("boards_reviewed") is True
        if key == "accounts.routines_decision":
            return filled(ws.onb.get("routines_decision"))
        return False

    def resume_present(self):
        """True when master_resume.md already holds resume facts (for example from an uploaded resume)."""
        ws = self.ws
        if any(filled(bullet(section(ws.secs, sec), lab)) for sec, lab in RESUME_LABELS.values()):
            return True
        body = [ln for ln in section(ws.secs, "Professional Summary") if ln.strip()]
        if body and all(filled(ln) for ln in body):
            return True
        for items in (ws.jobs(), ws.skills(), ws.schools(), ws.certs()):
            if items == "none" or items:
                return True
        return False

    # ---------- repeats ----------
    def rep(self, prefix):
        return self.state["repeat"].setdefault(prefix, {"index": 0, "done": False, "entries": 0})

    def existing_count(self, prefix):
        ws = self.ws
        if prefix == "resume.jobs":
            j = ws.jobs()
            return 0 if j == "none" else len(j)
        if prefix == "resume.skills":
            s = ws.skills()
            return 0 if s == "none" else len(s)
        if prefix == "resume.schools":
            s = ws.schools()
            return 0 if s == "none" else len(s)
        if prefix == "resume.certifications":
            c = ws.certs()
            return 0 if c == "none" else len(c)
        if prefix == "search.categories":
            return len([c for c in ws.configs if category_started(c)])
        return 0

    def cond(self, c):
        s = c.get("skipIf")
        if not s:
            return False
        key = s["key"]
        if key == "resume.no_work_history":
            return self.ws.jobs() == "none"
        if key == "resume.no_education":
            return self.ws.schools() == "none"
        if key == "resume.no_certifications":
            return self.ws.certs() == "none"
        return False

    def resolve(self, key, i):
        return key.replace("{i}", str(i))

    def instances(self):
        """Yield (card, index or None) in order, honoring repeat state."""
        out = []
        cards = self.cards
        n = len(cards)
        k = 0
        while k < n:
            c = cards[k]
            prefix = c.get("repeat")
            if not prefix:
                out.append((c, None))
                k += 1
                continue
            group = []
            while k < n and cards[k].get("repeat") == prefix:
                group.append(cards[k])
                k += 1
            if any(self.cond(g) for g in group):
                continue
            st = self.rep(prefix)
            existing = self.existing_count(prefix)
            if st["done"]:
                continue
            idx = max(st["index"], 0)
            if existing > st["entries"] and existing > idx:
                # entries added elsewhere (chat or import); continue after them
                idx = existing - 1
                if st.get("awaiting_more_after") is not None and st["awaiting_more_after"] < existing - 1:
                    st["awaiting_more_after"] = None
            templates = [g for g in group if g.get("role") != "more"]
            more = [g for g in group if g.get("role") == "more"]
            if st.get("awaiting_more_after") == idx or (existing > 0 and idx == existing - 1 and st.get("started_existing")):
                out.extend((g, idx) for g in more)
                continue
            if existing > idx + 1:
                pass
            out.extend((g, idx) for g in templates)
            out.extend((g, idx) for g in more)
        return out

    def card_questions(self, c, idx):
        qs = []
        for qq in c["questions"]:
            key = self.resolve(qq["key"], idx or 0)
            show = qq.get("showIf")
            if show:
                if key == "resume.pasted_text":
                    src = self.ws.onb.get("resume_source")
                    if src not in show["in"]:
                        continue
            qs.append((key, qq))
        return qs

    def open_questions(self, c, idx, include_skipped=False):
        res = []
        for key, qq in self.card_questions(c, idx):
            if c.get("control"):
                res.append((key, qq))
                continue
            if self.answered(key):
                continue
            if not include_skipped and key in self.state["skipped"]:
                continue
            res.append((key, qq))
        return res

    def render(self, c, idx, qs):
        title = c["title"].replace("{n}", str((idx or 0) + 1))
        out = {"id": c["id"], "title": title, "kind": c["kind"]}
        if c.get("note"):
            out["note"] = c["note"]
        questions = []
        for key, qq in qs:
            item = {"prompt": qq["prompt"].replace("{n}", str((idx or 0) + 1))}
            if c["kind"] == "card":
                item["options"] = [{"label": op["label"], "value": self.resolve(op["value"], idx or 0)} for op in qq["options"]]
                if qq.get("allowCustom"):
                    item["allowCustom"] = True
                if qq.get("multiSelect"):
                    item["multiSelect"] = True
            else:
                item["key"] = key
                if qq.get("optional"):
                    item["optional"] = True
            questions.append(item)
        out["questions"] = questions
        if c["kind"] == "chat":
            out["instructions"] = ("Ask these in chat. Reply lines can be 'key: value' (best), or answers in this order. "
                                   "Save the reply with: setup_cards.py apply <file|->")
        return out

    def find_next(self):
        for c, idx in self.instances():
            qs = self.open_questions(c, idx)
            if not qs:
                # a repeat template fully answered: continue
                continue
            if c.get("control"):
                # only ask "add another" if the entry has something or was skipped
                prefix = c["repeat"]
                entry_keys = self.entry_keys(prefix, idx)
                if not any(self.answered(k) or k in self.state["skipped"] for k in entry_keys) and self.existing_count(prefix) <= idx:
                    # nothing entered for this entry and nothing skipped: the template is still open
                    pass
            return c, idx, qs
        return None

    def entry_keys(self, prefix, idx):
        keys = []
        for c in self.cards:
            if c.get("repeat") == prefix and c.get("role") != "more":
                keys += [self.resolve(qq["key"], idx) for qq in c["questions"]]
        return keys

    def cmd_next(self, as_json=False):
        found = self.find_next()
        if not found:
            self.state["pending"] = None
            self.save_state()
            print(json.dumps({"done": True, "message": "No more cards to ask. Run status to see skipped or missing fields."}, indent=2))
            return 0
        c, idx, qs = found
        rendered = self.render(c, idx, qs)
        self.state["pending"] = {"id": c["id"], "index": idx, "kind": c["kind"],
                                 "questions": [{"key": key, "prompt": item["prompt"],
                                                "options": item.get("options", []),
                                                "allowCustom": item.get("allowCustom", c["kind"] == "chat"),
                                                "multiSelect": item.get("multiSelect", False)}
                                               for (key, qq), item in zip(qs, rendered["questions"])]}
        self.save_state()
        if c["kind"] == "chat" and not as_json:
            print(self.chat_text(rendered))
        else:
            print(json.dumps(rendered, indent=2, ensure_ascii=False))
        return 0

    @staticmethod
    def chat_text(rendered):
        qs = rendered["questions"]
        lines = [rendered["title"], ""]
        for n, item in enumerate(qs, 1):
            lines.append(f"{n}. {item['prompt']}")
        lines.append("")
        if len(qs) == 1:
            lines.append('Just reply with your answer, or say "skip" to skip it.')
        else:
            lines.append('Reply by number, for example "1. your answer". You can answer some now and the rest later, or say "skip" for any of them.')
        if rendered.get("note"):
            lines.append("Note: " + rendered["note"])
        return "\n".join(lines)

    # ---------- apply ----------
    @staticmethod
    def starts_answer(st, last_key, qs):
        """True when a line looks like the answer to a different question, so it is not a continuation."""
        t = re.sub(r"^[-*•]\s*", "", st).strip()
        mk = re.match(r"^([A-Za-z_][\w.\[\]{}]*)\s*(?:=|:)\s*(.*)$", t)
        if mk and mk.group(1) in [q["key"] for q in qs]:
            return True
        if re.match(r"^\d{1,2}\s*(?:[.):]\s+|\)\s*)", t):
            return True
        for q in qs:
            if q["key"] == last_key:
                continue
            for op in q["options"]:
                if op["value"] == t or op["label"].lower() == t.lower():
                    return True
            if q["key"] in POSITIVE_NONE_KEYS and t.lower().rstrip(".!") in ("yes", "no", "y", "n"):
                return True
        return False

    def cmd_apply(self, source, dry):
        pending = self.state.get("pending")
        if not pending:
            print("No pending card. Run 'next' first.")
            return 2
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
        card = next(c for c in self.cards if c["id"] == pending["id"])
        qs = pending["questions"]
        answers, skipped, problems = {}, [], []
        explicit = set()  # keys answered as "key: value"; their values are stored as written

        # continuation lines: extra lines under a "key: value" line belong to that key
        joined, last_key = [], None
        for raw in text.splitlines():
            st = raw.strip()
            mk = re.match(r"^([A-Za-z_][\w.\[\]{}]*)\s*(?:=|:)\s*(.*)$", re.sub(r"^[-*•]\s*", "", st))
            if mk and mk.group(1) in [q["key"] for q in qs]:
                last_key = mk.group(1)
                joined.append(st)
            elif st and last_key and not self.starts_answer(st, last_key, qs) and not any(op["value"] == st or op["label"].lower() == re.sub(r"^[-*•]\s*", "", st).lower()
                                             for q in qs for op in q["options"]) \
                    and not re.match(r"^\d{1,2}\s*(?:[.):]\s+|\)\s*)", st):
                joined[-1] = joined[-1] + "; " + re.sub(r"^[-*•]\s*", "", st)
            else:
                if not st:
                    last_key = None
                joined.append(st)
        text = "\n".join(joined)
        lines = [ln.strip() for ln in text.splitlines()]
        lines = [ln for ln in lines if ln]
        keys = [q["key"] for q in qs]

        if not lines or (len(lines) == 1 and lines[0].lower() in ("skip", "skipped", "skip all")):
            skipped = list(keys)
            lines = []

        # JSON reply
        if text.strip().startswith("{"):
            try:
                obj = json.loads(text)
                for k, v in obj.items():
                    answers[k] = v
                    explicit.add(k)
                lines = []
            except ValueError:
                pass

        free = []  # (position, text)
        keyed_multi = {}
        numbered = {}  # question index -> [texts]
        use_numbers = pending.get("kind") == "chat" or any(
            re.match(r"^\d{1,2}\s*[.):]\s+\S", re.sub(r"^[-*•]\s*", "", x)) for x in lines)
        last_num = None
        for pos, ln in enumerate(lines):
            ln2 = re.sub(r"^[-*•]\s*", "", ln).strip()
            mn = re.match(r"^(\d{1,2})\s*(?:[.):]\s+|\)\s*)(.*)$", ln2) if use_numbers else None
            if mn and 1 <= int(mn.group(1)) <= len(qs):
                n = int(mn.group(1)) - 1
                val = mn.group(2).strip()
                numbered.setdefault(n, [])
                if val:
                    numbered[n].append(val)
                last_num = n
                continue
            keyed = re.match(r"^([A-Za-z_][\w.\[\]{}]*)\s*(?:=|:)\s*", ln2)
            separate_key = bool(keyed and keyed.group(1) in keys)
            if last_num is not None and not separate_key and not any(op["value"] == ln2 for q in qs for op in q["options"]):
                numbered[last_num].append(ln2)  # continuation of a numbered answer
                continue
            last_num = None
            m = re.match(r"^([A-Za-z_][\w.\[\]{}]*)\s*(?:=|:)\s*(.*)$", ln2)
            if m and (m.group(1) in keys or m.group(1).split("=")[0] in keys):
                k, v = m.group(1), m.group(2).strip()
                explicit.add(k)
                if not v or v.lower() in ("skip", "skipped"):
                    skipped.append(k)
                elif k in keyed_multi or (k in answers and qs[keys.index(k)]["multiSelect"]):
                    keyed_multi.setdefault(k, [answers.get(k)] if k in answers else []).append(v)
                else:
                    answers[k] = v
                continue
            # option value anywhere in the line
            hit = None
            for q in qs:
                for op in q["options"]:
                    if op["value"] == ln2 or ln2.endswith(op["value"]):
                        hit = (q["key"], op["value"].split("=", 1)[1])
            if hit:
                k, v = hit
                if qs[keys.index(k)]["multiSelect"]:
                    keyed_multi.setdefault(k, []).append(v)
                elif k in answers and answers[k] != v:
                    problems.append(f"two different answers for {k}")
                else:
                    answers[k] = v
                continue
            # option label
            label_hits = []
            for q in qs:
                for op in q["options"]:
                    if op["label"].lower() == ln2.lower():
                        label_hits.append((q["key"], op["value"].split("=", 1)[1]))
            if len(label_hits) == 1:
                k, v = label_hits[0]
                if qs[keys.index(k)]["multiSelect"]:
                    keyed_multi.setdefault(k, []).append(v)
                else:
                    answers[k] = v
                continue
            if len(label_hits) > 1:
                problems.append(f"'{ln2}' matches more than one question; use the key=value form")
                continue
            if ln2.lower() in ("skip", "skipped"):
                free.append((pos, None))
                continue
            free.append((pos, ln2))

        for k, vals in keyed_multi.items():
            answers[k] = [v for v in vals if v is not None]

        for n, texts in numbered.items():
            q = qs[n]
            k = q["key"]
            if k in answers or k in keyed_multi:
                problems.append(f"question {n + 1} ({k}) was answered twice")
                continue
            if not texts or (len(texts) == 1 and texts[0].lower() in ("skip", "skipped")):
                skipped.append(k)
                continue
            vals = []
            for t in texts:
                hit = None
                for op in q["options"]:
                    if op["value"] == t or t.endswith(op["value"]) or op["label"].lower() == t.lower():
                        hit = op["value"].split("=", 1)[1]
                if hit is not None and (q["multiSelect"] or len(texts) == 1):
                    vals.append(hit)
                elif t == k or t.startswith(k + "=") or t.startswith(k + ":"):
                    vals.append(re.split(r"[=:]", t, 1)[1].strip())
                else:
                    vals.append(t)
            if q["multiSelect"] or self.is_list(k) or len(vals) > 1:
                answers[k] = vals if (q["multiSelect"] or self.is_list(k)) else "; ".join(vals)
            else:
                answers[k] = vals[0]

        # free text by order over questions not answered by key
        open_qs = [q for q in qs if q["key"] not in answers and q["key"] not in skipped]
        if free:
            texts = [t for _, t in free]
            if len(open_qs) == 1:
                q = open_qs[0]
                if any(t is None for t in texts):
                    skipped.append(q["key"])
                elif q["multiSelect"] or self.is_list(q["key"]) or q["key"] == "identity.links" or len(texts) == 1 \
                        or len(qs) == 1:  # a single free reply (possibly multi-line) to the only pending question
                    if len(texts) > 1 and not (q["multiSelect"] or self.is_list(q["key"])):
                        answers[q["key"]] = "\n".join(texts)
                    else:
                        answers[q["key"]] = texts if (q["multiSelect"] or self.is_list(q["key"]) or len(texts) > 1) else texts[0]
                else:
                    problems.append("several lines of text for one single-answer question")
            elif len(texts) == len(open_qs):
                for q, t in zip(open_qs, texts):
                    if t is None:
                        skipped.append(q["key"])
                    else:
                        answers[q["key"]] = t
            elif len(qs) == len(texts) and len(open_qs) != len(texts):
                for q, t in zip(qs, texts):
                    if q["key"] in answers:
                        continue
                    if t is None:
                        skipped.append(q["key"])
                    else:
                        answers[q["key"]] = t
            elif not open_qs:
                problems.append("extra text that does not match any question")
            else:
                problems.append(f"{len(texts)} free-text answer(s) for {len(open_qs)} unanswered question(s); "
                                "reply with 'key: value' lines so each answer maps to its question")

        if problems:
            print("AMBIGUOUS: nothing was written.")
            for p in problems:
                print(" - " + p)
            return 3

        # resume.no_* keys are asked positively ("Do you have any work history?"), so a plain
        # yes/no reply means the opposite of the stored value.
        for k in list(answers):
            if k in POSITIVE_NONE_KEYS and k not in explicit and isinstance(answers[k], str):
                a = answers[k].strip().lower().rstrip(".!")
                if a in ("yes", "y", "yeah", "yep", "yes i do", "i do"):
                    answers[k] = "no"
                elif a in ("no", "n", "nope", "none", "no i don't", "i don't"):
                    answers[k] = "yes"

        payload, control = {}, {}
        keep_default = []  # answered with "same": nothing to write, but counts as answered
        self._extra_pairs = {}
        notes = []
        for k, v in answers.items():
            if k not in keys:
                notes.append(f"ignored answer for {k}, which is not on the pending card")
                continue
            if card.get("control"):
                control[k] = v
                continue
            ok, conv, note = self.convert(k, v)
            if note:
                notes.append(note)
            if ok and conv is not None:
                payload[k] = conv
            elif ok and conv is None and k.startswith("search.categories[") and ".pay_floor." in k:
                keep_default.append(k)

        # skipped questions: record (control questions skipped mean "no more")
        for k in skipped:
            if card.get("control"):
                control[k] = "no"
            elif k not in self.state["skipped"] and k not in payload:
                self.state["skipped"].append(k)

        payload.update(self._extra_pairs)
        result = {"card": pending["id"], "answers": payload, "skipped": [k for k in skipped if k not in payload]}
        if keep_default:
            result["kept_default"] = keep_default
        if control:
            result["control"] = control

        if dry:
            print("DRY RUN: " + json.dumps(result, indent=2, ensure_ascii=False))
            for n in notes:
                print("note: " + n)
            return 0

        if payload:
            inbox = self.root / "inbox"
            inbox.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8", dir=str(inbox)) as f:
                json.dump(payload, f, ensure_ascii=False)
                tmp = f.name
            try:
                proc = subprocess.run([sys.executable, str(HERE / "import_form.py"), tmp, "--root", str(self.root)],
                                      capture_output=True, text=True)
            finally:
                Path(tmp).unlink(missing_ok=True)
            print(proc.stdout.strip())
            if proc.returncode != 0:
                print(proc.stderr.strip())
                return proc.returncode
            for k in payload:
                if k not in self.state["answered"]:
                    self.state["answered"].append(k)
                if k in self.state["skipped"]:
                    self.state["skipped"].remove(k)
        for k in keep_default:
            if k not in self.state["answered"]:
                self.state["answered"].append(k)
            if k in self.state["skipped"]:
                self.state["skipped"].remove(k)

        if card.get("repeat"):
            prefix = card["repeat"]
            st = self.rep(prefix)
            idx = pending["index"] or 0
            if card.get("control"):
                v = str(control.get(prefix + ".add_another", "")).strip().lower()
                if v in ("yes", "y", "yes, add another"):
                    st["index"] = idx + 1
                    st["awaiting_more_after"] = None
                    st["started_existing"] = False
                else:
                    st["done"] = True
            else:
                st["entries"] = max(st["entries"], self.existing_count(prefix))
        # specific answers for eeo
        if payload.get("privacy.eeo") == "specific":
            notes.append("privacy.eeo: ask in chat which demographic answers to use, then save them as privacy.eeo.<question>")
        if payload.get("identity.links") and isinstance(payload.get("identity.links"), dict) is False:
            pass
        self.state["pending"] = None
        self.save_state()
        print(json.dumps(result, indent=2, ensure_ascii=False))
        for n in notes:
            print("note: " + n)
        return 0

    def is_list(self, key):
        if key in self.ws.schema:
            return self.ws.schema[key]["type"] in ("list",)
        if key.startswith("search.boards."):
            return True
        m = re.match(r"^search\.categories\[\d+\]\.(.+)$", key)
        if m:
            return m.group(1) in ("keywords", "category_keywords", "exclude_keywords", "excluded_companies", "locations",
                                  "local_areas", "remote.allowed_regions", "dealbreakers", "employment_types", "platforms",
                                  "experience_rule.skills_lacking") or m.group(1).endswith(".terms")
        return False

    def convert(self, key, v):
        note = None
        if isinstance(v, list):
            vals = [str(x).strip() for x in v]
        else:
            vals = None
        s = v if isinstance(v, str) else None
        if key == "identity.links":
            if s is not None and s.strip().lower() in ("none", "no", "n/a"):
                return True, "none", None
            links = {}
            text = s if s is not None else "\n".join(vals)
            for part in re.split(r"[\n,;]+", text):
                part = part.strip()
                if not part:
                    continue
                m = re.search(r"(https?://\S+|www\.\S+|\b[\w-]+\.(?:com|org|net|io|dev|me)\S*)", part)
                if not m:
                    continue
                url = m.group(1)
                label = part[:m.start()].strip(" :-=").lower()
                site = None
                for name, dom in LINK_SITES:
                    if dom in url.lower():
                        site = name
                if not site:
                    site = re.sub(r"\W+", "_", label) if label else "website"
                    if "portfolio" in label:
                        site = "portfolio"
                    elif "showreel" in label or "reel" in label:
                        site = "showreel"
                links[site] = url
            if not links:
                return False, None, f"identity.links: could not find a URL in {text!r}; not saved"
            return True, links, None
        if key == "privacy.eeo":
            if s is not None and s.strip().lower() == "specific":
                return False, None, None
            if s is not None and "decline" in s.lower():
                return True, "decline", None
            if s is not None:
                return True, s.strip(), "privacy.eeo saved as typed text"
        if key == "search.boards_reviewed":
            answer = str(v).strip().lower()
            if v is False or answer in ("no", "false", "n", "0"):
                return True, "no", None
            if answer in ("none", "no company boards for now"):
                return True, "none", None
            return True, "yes", None
        # a category pay floor of "same" keeps the overall floor copied into the category
        if re.match(r"^search\.categories\[\d+\]\.pay_floor\.(annual|hourly)$", key) and s is not None                 and s.strip().lower() in ("same", "same as my overall floor", "same as overall"):
            return True, None, f"{key}: keeping the overall pay floor"
        if key == "accounts.routines_decision":
            if s is not None and s.strip().lower() == "scheduled":
                return True, "scheduled", None
        if vals is not None:
            if self.is_list(key) or key == "preferences.platforms":
                return True, vals, None
            return True, "; ".join(vals), None
        if s is not None and self.is_list(key):
            items = [x.strip() for x in re.split(r"[\n;]+", s) if x.strip()]
            if len(items) == 1 and items[0].lower() in ("none", "n/a"):
                return True, [], None
            return True, items, None
        if key == "education.skill_years" or key.startswith("education.skill_years"):
            pairs = {}
            for ln in re.split(r"[\n;]+", s or ""):
                m = re.match(r"^\s*[-*•]?\s*(.+?)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)?\s*$", ln)
                if m:
                    pairs["education.skill_years." + m.group(1).strip()] = float(m.group(2)) if "." in m.group(2) else int(m.group(2))
            if not pairs:
                return False, None, "education.skill_years: use 'skill: years' per line; not saved"
            self._extra_pairs = pairs
            return True, None, None
        return True, s.strip() if s is not None else v, None

    # ---------- status ----------
    def cmd_status(self):
        remaining_cards = 0
        remaining_questions = 0
        skipped_open = []
        for c, idx in self.instances():
            qs = self.open_questions(c, idx)
            if qs:
                remaining_cards += 1
                remaining_questions += len([1 for k, _ in qs if not c.get("control")])
            for k, _ in self.open_questions(c, idx, include_skipped=True):
                if k in self.state["skipped"] and not c.get("control"):
                    skipped_open.append(k)
        req_missing = []
        for key, spec in self.ws.schema.items():
            if spec.get("required") and not self.answered(key):
                req_missing.append(key)
        md_todo = self.ws.md.count("{{TODO")
        out = {
            "cards_remaining": remaining_cards,
            "questions_remaining": remaining_questions,
            "required_standard_answers_missing": len(req_missing),
            "missing_required": req_missing,
            "master_resume_placeholders": md_todo,
            "skipped_unanswered": skipped_open,
            "pending_card": (self.state.get("pending") or {}).get("id"),
        }
        print(json.dumps(out, indent=2))
        return 0

    def cmd_reset(self):
        self.state["skipped"] = []
        self.state["repeat"] = {}
        self.state["pending"] = None
        self.save_state()
        print("Cleared skipped questions and repeat decisions.")
        return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=None, help="workspace root (default: folder above tools/)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS, help="workspace root (default: folder above tools/)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    nx = sub.add_parser("next", parents=[common])
    nx.add_argument("--json", action="store_true", help="print chat groups as JSON instead of a numbered list")
    a = sub.add_parser("apply", parents=[common])
    a.add_argument("reply", help="file with the reply, or - for stdin")
    a.add_argument("--dry-run", action="store_true")
    sub.add_parser("status", parents=[common])
    sub.add_parser("reset", parents=[common])
    # allow --root after the command too
    argv = sys.argv[1:]
    args = ap.parse_args(argv)
    root = Path(args.root).expanduser().resolve() if args.root else HERE.parent
    eng = Engine(root)
    if args.cmd == "next":
        return eng.cmd_next(getattr(args, "json", False))
    if args.cmd == "apply":
        return eng.cmd_apply(args.reply, args.dry_run)
    if args.cmd == "status":
        return eng.cmd_status()
    if args.cmd == "reset":
        return eng.cmd_reset()
    return 1


if __name__ == "__main__":
    sys.exit(main())
