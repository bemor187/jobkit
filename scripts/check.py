#!/usr/bin/env python3
"""One-command local checks for jobkit (standard library only)."""

import os
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
failures = []


def report(ok, label, detail=""):
    mark = "ok" if ok else "FAIL"
    line = "[%s] %s" % (mark, label)
    if detail:
        line += ": " + detail
    print(line)
    if not ok:
        failures.append(label)


def find_files(suffix):
    found = []
    for base in (ROOT, SKILLS):
        if base == ROOT:
            direct = [ROOT / "install.sh"] if suffix == ".sh" else []
            found.extend(p for p in direct if p.exists())
            continue
        found.extend(sorted(p for p in base.rglob("*" + suffix) if p.is_file()))
    return found


def check_python():
    files = find_files(".py")
    with tempfile.TemporaryDirectory(prefix="jobkit-check-") as tmp:
        env = dict(os.environ)
        env["PYTHONPYCACHEPREFIX"] = tmp
        r = subprocess.run(
            [sys.executable, "-m", "compileall", "-q", str(SKILLS)],
            cwd=str(ROOT), env=env, capture_output=True, text=True,
        )
    detail = "%d file(s)" % len(files)
    if r.returncode != 0:
        detail = (r.stdout + r.stderr).strip() or "compileall failed"
    report(r.returncode == 0, "python syntax", detail)


def check_shell():
    files = find_files(".sh")
    bash = shutil.which("bash")
    if not bash:
        print("[skip] shell syntax: bash not found")
        return
    bad = []
    for path in files:
        r = subprocess.run([bash, "-n", str(path)], capture_output=True, text=True)
        if r.returncode != 0:
            bad.append("%s: %s" % (path.relative_to(ROOT), (r.stderr or r.stdout).strip()))
    report(not bad, "shell syntax", "; ".join(bad) if bad else "%d file(s)" % len(files))


def check_json():
    files = find_files(".json")
    bad = []
    for path in files:
        try:
            with path.open("r", encoding="utf-8") as f:
                json.load(f)
        except Exception as e:
            bad.append("%s: %s" % (path.relative_to(ROOT), e))
    report(not bad, "json parse", "; ".join(bad) if bad else "%d file(s)" % len(files))


def check_tests():
    script = SKILLS / "jobkit-setup" / "scripts" / "test_package.py"
    r = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(ROOT), capture_output=True, text=True,
    )
    ok = r.returncode == 0 and "ALL TESTS PASSED" in r.stdout
    detail = ""
    if not ok:
        detail = ((r.stdout or "") + (r.stderr or "")).strip()[-2000:] or "exit %d" % r.returncode
    report(ok, "test_package.py", detail)


def main():
    print("jobkit checks (%s)" % ROOT)
    check_python()
    check_shell()
    check_json()
    check_tests()
    if failures:
        print("CHECKS FAILED: %s" % ", ".join(failures))
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
