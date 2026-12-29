#!/usr/bin/env python3
"""Shared paths, configuration, and job identity helpers. Python 3.9+ standard library."""
import argparse, csv, datetime, difflib, hashlib, html, json, os, re, sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote, urlsplit

def discover_root():
    for p in Path(__file__).resolve().parents:
        if (p / ".jobbot-root").is_file():
            return str(p)
    return "/workspace/job-search"

def parser(doc):
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    default = os.environ.get("JOBBOT_ROOT") or discover_root()
    ap.add_argument("--root", default=default, help="job-search workspace (default: JOBBOT_ROOT, installed root, or /workspace/job-search)")
    return ap

def root_of(a):
    return Path(a.root).expanduser().resolve()

def load(path, default=None):
    p = Path(path)
    if not p.exists():
        if default is not None:
            return default
        raise SystemExit(f"Missing file: {p}")
    with p.open(encoding="utf-8") as f:
        return json.load(f)

def save(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, p)

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(str(s or ""))).strip()

def strip_html(s):
    return clean(re.sub(r"<[^>]+>", " ", html.unescape(str(s or ""))))

def norm(s):
    return re.sub(r"[\W_]+", " ", str(s or "").casefold()).strip()

def has(text, term):
    term = str(term or "").strip()
    if not term:
        return False
    pat = r"\s+".join(re.escape(x) for x in term.split())
    return bool(re.search(r"(?<!\w)" + pat + r"(?!\w)", str(text or ""), re.I))

def first(text, terms):
    for t in terms or []:
        if has(text, t):
            return t
    return None

LOG_FIELDS = "timestamp,platform,category,job_title,company,location,url,score,status,reason".split(",")
STATUSES = {"found","scored","to_apply","manual_review","skipped","package_ready","applied","blocked_login","blocked_captcha","blocked"}

def now(root=None):
    tz = None
    if root:
        try:
            name = load(Path(root) / "standard_answers.json", {}).get("identity", {}).get("timezone")
            if name:
                from zoneinfo import ZoneInfo
                tz = ZoneInfo(name)
        except Exception:
            tz = None
    return datetime.datetime.now(tz).astimezone(tz) if tz else datetime.datetime.now().astimezone()

def host_is(host, domain):
    host = (host or "").lower().split(":")[0]
    return host == domain or host.endswith("." + domain)

def indeed_host(host):
    h = (host or "").lower().split(":")[0]
    return bool(re.search(r"(^|\.)indeed\.(com|[a-z]{2,3}|co\.[a-z]{2}|com\.[a-z]{2}|com\.[a-z]{2})$", h))

def canonical(url):
    u = html.unescape(str(url or "").strip())
    if not u:
        return ""
    for _ in range(3):
        try:
            p = urlsplit(u)
        except ValueError:
            return u
        host = (p.hostname or "").lower()
        q = parse_qs(p.query)
        if indeed_host(host):
            if re.search(r"unsubscribe|settings|email.*preferences", p.path, re.I):
                return u
            jk = (q.get("jk") or q.get("vjk") or [""])[0]
            if re.fullmatch(r"[A-Za-z0-9]{8,32}", jk or ""):
                return "https://www.indeed.com/viewjob?jk=" + jk.lower()
        if host_is(host, "linkedin.com"):
            m = re.search(r"/(?:comm/)?jobs/view/(?:[^/?]*?-)?(\d+)(?:[/?]|$)", p.path + "/")
            jid = m.group(1) if m else (q.get("currentJobId") or [""])[0]
            if jid and str(jid).isdigit():
                return "https://www.linkedin.com/jobs/view/" + str(jid)
        nested = None
        for k in ("url", "u", "redirect", "redirect_url", "redirectUrl", "target", "destination", "dest"):
            for v in q.get(k, []):
                v = v.strip()
                if v.startswith(("http://", "https://")):
                    nested = v
                    break
            if nested:
                break
        if not nested:
            break
        candidate = canonical_wrapped(nested)
        if candidate:
            return candidate
        break
    return u

def canonical_wrapped(u):
    # Only unwrap redirects that lead to recognized job boards.
    try:
        p = urlsplit(u)
    except ValueError:
        return ""
    h = (p.hostname or "").lower()
    if indeed_host(h) or host_is(h, "linkedin.com"):
        c = canonical(u)
        if re.match(r"https://www\.(indeed\.com/viewjob\?jk=|linkedin\.com/jobs/view/\d+$)", c):
            return c
    return ""

def url_key(url):
    u = canonical(url)
    if not u:
        return ""
    try:
        p = urlsplit(u)
    except ValueError:
        return u
    if p.netloc == "www.indeed.com" and p.path == "/viewjob":
        return "indeed:" + parse_qs(p.query).get("jk", [""])[0]
    if p.netloc == "www.linkedin.com" and re.fullmatch(r"/jobs/view/\d+", p.path):
        return "linkedin:" + p.path.rsplit("/", 1)[1]
    # Keep meaningful query IDs (e.g. Greenhouse gh_jid); drop tracking parameters.
    pairs = []
    from urllib.parse import parse_qsl, urlencode
    for k, v in parse_qsl(p.query, keep_blank_values=True):
        if k.lower().startswith("utm_") or k.lower() in {"trk","trackingid","ref","refid","source","from","fbclid","gclid"}:
            continue
        pairs.append((k, v))
    return p.netloc.lower().removeprefix("www.") + p.path.rstrip("/") + ("?" + urlencode(sorted(pairs)) if pairs else "")

def name_key(company, title):
    c, t = norm(company), norm(title)
    return (c, t) if c and t else None

def normalize(card, platform=""):
    c = dict(card)
    c["title"] = clean(c.get("title") or c.get("job_title"))
    c["company"] = clean(c.get("company"))
    c["location"] = clean(c.get("location") or c.get("loc"))
    sal = c.get("salary")
    if sal is None or sal == "":
        sal = c.get("sal")
    c["salary"] = clean(sal) or None
    c["url"] = canonical(c.get("url"))
    c["platform"] = c.get("platform") or platform or ("ats" if c.get("ats") else "")
    c.pop("loc", None)
    c.pop("sal", None)
    ident = url_key(c["url"]) or "|".join([norm(c["company"]), norm(c["title"])])
    if not c.get("id"):
        c["id"] = hashlib.sha256(ident.encode()).hexdigest()[:16]
    c["id"] = str(c["id"])
    return c

class Index:
    def __init__(self):
        self.urls = set()
        self.names = set()

    def add(self, company, title, url):
        k = url_key(url)
        if k:
            self.urls.add(k)
        n = name_key(company, title)
        if n:
            self.names.add(n)

    def seen(self, c):
        k = url_key(c.get("url"))
        n = name_key(c.get("company"), c.get("title"))
        return bool((k and k in self.urls) or (n and n in self.names))

    def add_card(self, c):
        self.add(c.get("company"), c.get("title"), c.get("url"))

def read_log(root):
    p = Path(root) / "application_log.csv"
    if not p.exists():
        raise SystemExit(f"Missing application log: {p}. Run init_workspace.sh first.")
    with p.open(newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        if r.fieldnames != LOG_FIELDS:
            raise SystemExit(f"Unexpected log header in {p}")
        return list(r)

def log_index(root):
    ix = Index()
    for r in read_log(root):
        ix.add(r["company"], r["job_title"], r["url"])
    return ix

def fresh_cards(cards, root, platform=""):
    ix = log_index(root)
    out = []
    used_ids = set()
    for raw in cards:
        c = normalize(raw, platform)
        if ix.seen(c):
            continue
        ix.add_card(c)
        if c["id"] in used_ids:
            c["id"] = hashlib.sha256((url_key(c["url"]) + c["title"] + c["company"]).encode()).hexdigest()[:16]
        used_ids.add(c["id"])
        out.append(c)
    return out

def configs(root):
    out = {}
    for p in sorted((Path(root) / "job_configs").glob("*.json")):
        c = load(p)
        if c.get("active", True):
            out[c.get("category") or p.stem] = c
    if not out:
        raise SystemExit("No active category configs in " + str(Path(root) / "job_configs"))
    return out

def choose_config(card, cfgs):
    title = card.get("title") or ""
    kw = card.get("kw") or ""
    best, score = None, 0
    for name, c in cfgs.items():
        terms = list(c.get("keywords") or []) + list(c.get("category_keywords") or [])
        s = max([len(t) + 100 for t in terms if has(title, t)] + [len(t) for t in terms if kw and has(kw, t)] + [0])
        if s > score:
            best, score = name, s
    if best:
        return best, cfgs[best]
    cat = card.get("category")
    if cat in cfgs:
        return cat, cfgs[cat]
    name = "general" if "general" in cfgs else next(iter(cfgs))
    return name, cfgs[name]

REMOTE = re.compile(r"\b(remote|work from home|wfh|home[- ]based|telecommut\w*|anywhere|worldwide)\b", re.I)

def location_bucket(card, cfg):
    loc = clean(card.get("location") or card.get("loc"))
    title = clean(card.get("title"))
    remote = cfg.get("remote") or {}
    is_remote = bool(REMOTE.search(loc) or REMOTE.search(title) or card.get("remote") is True or str(card.get("workplace_type","")).lower() == "remote")
    exact = [norm(x) for x in remote.get("accept_exact_locations", [])]
    local_terms = [str(x) for x in (cfg.get("local_areas") or [])]
    # A full search location such as "City, Region" also permits matching its city.
    for x in cfg.get("locations") or []:
        local_terms.append(str(x))
    is_local = bool(cfg.get("local_enabled") and first(loc, local_terms))
    hybrid = bool(has(loc, "hybrid") or has(title, "hybrid") or str(card.get("workplace_type","")).lower() == "hybrid")
    if hybrid:
        if is_local and cfg.get("hybrid_enabled"):
            return "local", "local hybrid"
        if not is_remote:
            return "other", "hybrid location not accepted"
    if is_remote or (loc and norm(loc) in exact):
        if remote.get("enabled"):
            allowed = remote.get("allowed_regions") or []
            if norm(loc) in exact or first(loc, allowed):
                return "remote", "remote in an allowed region"
            rest = REMOTE.sub("", loc)
            rest = re.sub(r"[\s,;:/()\-–—]+", "", rest).lower()
            if not rest:
                return "remote", "remote; geographic eligibility unlisted"
            if is_local:
                return "local", "local listing mentioning remote work"
        elif is_local and not hybrid:
            # A remote-only job is not accepted merely because the employer is nearby.
            return "other", "remote work not accepted"
        if not remote.get("enabled"):
            return "other", "remote work not accepted"
        return "other", "remote but outside allowed regions"
    if is_local:
        if cfg.get("onsite_enabled"):
            return "local", "within configured local areas"
        return "other", "onsite work not accepted"
    if not loc:
        return "other", "location unlisted"
    return "other", "outside configured local and remote areas"
