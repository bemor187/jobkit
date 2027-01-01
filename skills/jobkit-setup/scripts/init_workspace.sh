#!/usr/bin/env bash
# Create a fresh job-search workspace and install every bundled tool.
# Usage: bash init_workspace.sh [ROOT] [--skills-dir DIR] [--update-tools]
# Default ROOT: JOBBOT_ROOT or /workspace/job-search.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
export JOBBOT_INIT_DIR="$SCRIPT_DIR"
command -v python3 >/dev/null 2>&1 || { echo "python3 is required" >&2; exit 1; }

python3 - "$@" <<'PY'
import argparse, os, shutil, sys
from pathlib import Path

ap=argparse.ArgumentParser(description="Initialize the portable job-search workspace.")
ap.add_argument("root",nargs="?",default=os.environ.get("JOBBOT_ROOT") or "/workspace/job-search")
ap.add_argument("--skills-dir",action="append",default=[],help="directory containing all exported skill folders; may be repeated")
ap.add_argument("--update-tools",action="store_true",help="replace installed scripts; preserve all user data")
a=ap.parse_args()

here=Path(os.environ["JOBBOT_INIT_DIR"]).resolve()
root=Path(a.root).expanduser().resolve()
names=["jobkit-setup","jobkit-indeed-scan","jobkit-tailored-apply","jobkit-score-decide",
       "jobkit-linkedin-scan","jobkit-ats-sweep","jobkit-email-alerts","jobkit-profile-check"]
search=[Path(x).expanduser().resolve() for x in a.skills_dir]
search += [here.parent.parent]

found={}
for name in names:
 for base in search:
  p=base/name
  if (p/"SKILL.md").is_file():
   found[name]=p;break
# The setup skill carries a bundle so initialization also works when imported
# skills are stored in separate directories.
bundle=here.parent/"assets"/"bundle"
for name in names:
 if name not in found and (bundle/name).is_dir():
  found[name]=bundle/name
missing=[n for n in names if n not in found]
if missing:
 sys.exit("Missing skill folders: "+", ".join(missing)+". Pass --skills-dir with the folder containing all skills.")

if root.exists() and not root.is_dir():
 sys.exit(f"Not a directory: {root}")
if root.exists() and any(root.iterdir()) and not (root/".jobbot-root").is_file():
 sys.exit(f"Refusing to initialize a non-empty directory that is not a portable job-search workspace: {root}")

ref=found["jobkit-setup"]/"references"
copies=[];seen=set()
for name in names:
 for p in sorted((found[name]/"scripts").glob("*.py")):
  if p.name.startswith("test_"):
   dest=Path("tests")/name/p.name
  else:
   dest=Path("tools")/p.name
  if str(dest) in seen:sys.exit("Duplicate installed filename: "+str(dest))
  seen.add(str(dest));copies.append((p,dest))

cards=found["jobkit-setup"]/"scripts"/"setup_cards.json"
copies.append((cards,Path("tools/setup_cards.json")))
version=here.parent.parent.parent/"VERSION"
if version.is_file():
 copies.append((version,Path("tools/VERSION")))

data=[
 (ref/"profile_template.md",Path("master_resume.md")),
 (ref/"standard_answers_template.json",Path("standard_answers.json")),
 (ref/"job_config_template.json",Path("job_configs/general.json")),
 (ref/"application_log.csv",Path("application_log.csv")),
 (ref/"source_blocks.json",Path("source_blocks.json")),
 (ref/"onboarding_template.json",Path("onboarding.json")),
 (found["jobkit-ats-sweep"]/"references/boards_template.json",Path("boards.json")),
]
for p in sorted(ref.glob("*")):
 if p.is_file():data.append((p,Path("reference")/p.name))
data.append((ref/"answer_schema.json",Path("tools/answer_schema.json")))
for p,d in copies+data:
 if not p.is_file():sys.exit("Missing package file: "+str(p))

root.mkdir(parents=True,exist_ok=True)
root.chmod(0o700)
(root/".jobbot-root").write_text("portable job-search workspace\n")
for d in ("runs","applications","inbox","job_configs","tools","reference"):
 (root/d).mkdir(exist_ok=True)

for p,d in copies:
 target=root/d;target.parent.mkdir(parents=True,exist_ok=True)
 if not target.exists() or a.update_tools:shutil.copy2(p,target)
for p,d in data:
 target=root/d;target.parent.mkdir(parents=True,exist_ok=True)
 if not target.exists() or (a.update_tools and str(d).startswith("tools/")):
  shutil.copy2(p,target)

print(f"Initialized {root}")
print(f"Next: read {root/'reference'/'setup_checklist.md'}")
PY
