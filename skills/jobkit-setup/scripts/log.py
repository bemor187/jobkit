#!/usr/bin/env python3
"""Append-only application log.
  log.py check <url | "company|title">     exit 0 if a match exists, 1 if not
  log.py preapply --url URL --company C --title T
                                           exit 1 if already applied; otherwise 0
  log.py append platform category title company location url score status reason
  status "applied" requires --confirmation TEXT showing the submission confirmation.
"""
import re
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import fcntl
from contextlib import contextmanager

@contextmanager
def locked(root):
    root = Path(root)
    with (root / ".application_log.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)

def matches(rows, company="", title="", url="", fuzzy=False):
    out = []
    k = url_key(url)
    n = name_key(company, title)
    for r in rows:
        hit = bool(k and k == url_key(r["url"]))
        rn = name_key(r["company"], r["job_title"])
        if n and rn:
            if n == rn:
                hit = True
            elif fuzzy:
                c, t = n
                rc, rt = rn
                same_c = c == rc or difflib.SequenceMatcher(None, c, rc).ratio() > .8
                if same_c and difflib.SequenceMatcher(None, t, rt).ratio() > .6:
                    hit = True
        if hit:
            out.append(r)
    return out

def valid_url(url):
    u = str(url or "").strip()
    if not u or any(c.isspace() for c in u):
        return False
    try:
        p = urlsplit(u)
    except ValueError:
        return False
    return p.scheme in ("http", "https") and bool(p.hostname)

def write_row(root, values):
    """Caller must hold locked(root)."""
    p = Path(root) / "application_log.csv"
    read_log(root)
    with p.open("a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([now(root).isoformat(timespec="seconds")] + ["" if v is None else str(v) for v in values])

def append(root, values, confirmation=None):
    if len(values) != 9:
        raise SystemExit("append needs 9 values: platform category title company location url score status reason")
    v = ["" if x is None else str(x) for x in values]
    status = v[7]
    if status not in STATUSES:
        raise SystemExit("Unknown status: " + status)
    score = v[6].strip()
    if score and (not re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", score) or not 0 <= float(score) <= 10):
        raise SystemExit(f"Invalid score \"{v[6]}\": must be empty or a number from 0 to 10")
    v[5] = canonical(v[5])
    if not valid_url(v[5]):
        raise SystemExit(f"Invalid URL \"{v[5]}\": must be an http:// or https:// URL with a host")
    with locked(root):
        if status == "applied":
            if not confirmation or not confirmation.strip():
                raise SystemExit("Refusing to log applied without --confirmation text from the site.")
            prior = matches(read_log(root), v[3], v[2], v[5])
            if any(r["status"] == "applied" for r in prior):
                raise SystemExit("Refusing duplicate applied entry.")
            v[8] = (v[8] + "; confirmation: " + clean(confirmation)).strip("; ")
        write_row(root, v)

def show(rows):
    for r in rows:
        print(f"  {r['status']}: {r['company']} | {r['job_title']} | {r['url']} | {r['reason']}")

def main():
    ap = parser(__doc__)
    ap.add_argument("command", choices=["check","preapply","append"])
    ap.add_argument("values", nargs="*")
    ap.add_argument("--url", default="")
    ap.add_argument("--company", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--confirmation")
    ap.add_argument("--fuzzy", action="store_true", help="also show similar company/title matches")
    # Values such as reasons may start with '-'; use parse_intermixed where possible.
    a = ap.parse_intermixed_args()
    root = root_of(a)
    if a.command == "append":
        append(root, a.values, a.confirmation)
        print("appended")
        return 0
    rows = read_log(root)
    if a.command == "preapply":
        if not a.url and not name_key(a.company, a.title):
            raise SystemExit("Give --url or both --company and --title.")
        found = matches(rows, a.company, a.title, a.url, fuzzy=True)
        exact = matches(rows, a.company, a.title, a.url)
        show(found)
        if any(r["status"] == "applied" for r in exact):
            print("ALREADY APPLIED")
            return 1
        if any(r["status"] == "applied" for r in found):
            print("POSSIBLE DUPLICATE: similar job already applied; ask the user")
            return 1
        print("NOT APPLIED")
        return 0
    if len(a.values) != 1:
        raise SystemExit(__doc__)
    q = a.values[0]
    if "|" in q:
        c, t = q.split("|", 1)
        found = matches(rows, c, t, fuzzy=a.fuzzy)
    else:
        found = matches(rows, url=q)
    if found:
        print("EXISTS")
        show(found)
        return 0
    print("NOT FOUND")
    return 1

if __name__ == "__main__":
    sys.exit(main())
