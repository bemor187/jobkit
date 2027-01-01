# jobkit

Scripts and skill instructions for a Grok Bot job-application assistant: scan LinkedIn, company career boards and Indeed/LinkedIn job-alert emails, score each job against your own rules, log every decision once, and build truthful tailored resume and cover letter PDFs.

Contains no personal data. Each user fills in their own profile during setup.

## Install
```bash
curl -fsSL https://raw.githubusercontent.com/bemor187/jobkit/main/install.sh | bash -s -- /workspace/job-search
```
Rerunning it updates the tools and never overwrites your data.

## Test
```bash
python3 scripts/check.py
```

`scripts/check.py` byte-compiles every `.py` under `skills/`, syntax-checks `install.sh` and every `.sh` under `skills/` with `bash -n` (when bash is installed), parses every `.json` under `skills/`, and runs `skills/jobkit-setup/scripts/test_package.py`. To run only the package test:

```bash
python3 skills/jobkit-setup/scripts/test_package.py
```

Requires Python 3.9+ (standard library only).

## Skills

| Skill folder | Purpose |
|---|---|
| `jobkit-ats-sweep` | Company career-board job sweep |
| `jobkit-email-alerts` | Discover jobs through email alerts |
| `jobkit-getting-started` | First conversation with a new owner |
| `jobkit-indeed-scan` | Indeed job scan |
| `jobkit-linkedin-scan` | LinkedIn guest job scan |
| `jobkit-profile-check` | Profile completeness and skill-crossover checks |
| `jobkit-score-decide` | Score, decide, and package jobs |
| `jobkit-setup` | Set up a personal job-application bot |
| `jobkit-tailored-apply` | Tailored job application |

Each purpose is the heading of that skill's `SKILL.md`.

## Workspace layout

A fresh install (`bash install.sh <root>`) creates:

```text
<root>/
  .jobbot-root            marker that tells the installer this is a jobkit workspace
  tools/                  installed scripts and setup data (copied by the installer)
  tests/                  installed package test (tests/jobkit-setup/test_package.py)
  reference/              setup checklist, templates and field guide
  master_resume.md        your profile; the source of truth for every application
  standard_answers.json   your application answers
  onboarding.json         setup and account state
  job_configs/            search and scoring rules (general.json by default)
  application_log.csv     append-only log of every decision
  source_blocks.json      source backoff state
  boards.json             company career boards to scan
  runs/                   scan, decision and summary outputs
  applications/           generated resume and cover letter packages
  inbox/                  alert emails and setup imports
```

## Updating

Rerun the installer against the same workspace:

```bash
bash install.sh /workspace/job-search
```

The installer detects `.jobbot-root`, replaces the installed scripts in `tools/` (`--update-tools`), and leaves user data alone. Your data lives in the workspace, not in the repo: `master_resume.md`, `standard_answers.json`, `onboarding.json`, `job_configs/`, `application_log.csv`, `source_blocks.json`, `boards.json`, `runs/`, `applications/` and `inbox/`. The default workspace is `/workspace/job-search`; pass another path or set `JOBBOT_ROOT` to change it.

## Platforms

The application-log scripts (`tools/log.py` and `tools/bulk_append.py`) use `fcntl` file locks, so they run on Linux, macOS and WSL, not native Windows. Everything else uses only the Python standard library.

## Rules the tools enforce
- Never invent experience, dates, titles or credentials; a never-claim list blocks terms you don't have.
- The application log is append-only, and a job is never applied to twice.
- Nothing is scanned or submitted until setup is complete and confirmed.
