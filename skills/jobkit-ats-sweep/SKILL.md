---
name: jobkit-ats-sweep
description: Use this when searching public company career boards and open job boards without logging in.
---

# Company career-board job sweep

## Workspace
The default workspace is `/workspace/job-search`; call it `<root>`. On first run, follow **jobkit-setup**, which initializes `<root>` and copies all scripts into `<root>/tools/`. If this skill's scripts are missing from an existing workspace, rerun the setup initializer; it preserves user data.
Installed scripts detect their workspace automatically. To use another location, pass `--root <path>` or set `JOBBOT_ROOT`. Run `python3 <root>/tools/validate_setup.py --root <root>` before starting. If setup is incomplete, stop and finish onboarding.
Create runs in `<root>/runs/YYYY-MM-DD_HHMM/`. The user's facts and preferences live only in the workspace, never in the shared skill.

## Run
```bash
python3 <root>/tools/ats_scan.py <run>
python3 <root>/tools/ats_scan.py <run> --all
python3 <root>/tools/ats_scan.py <run> --refresh-boards
```
The first command reads live boards and open job boards. `--all` also probes candidate boards; use it occasionally, about once a month. `--refresh-boards` updates the board list from that run's `source_status.json`.

The scan writes `<run>/hits.json`, containing deduplicated, previously unseen jobs whose titles and locations match active configs, and `<run>/source_status.json`. `hits.json` also contains off-keyword jobs in acceptable locations that overlap the user's verified skills or have no description yet, unless an exclusion or hard rule rejects them; the scan prints `crossover candidates kept N`. Hand `hits.json` to **jobkit-score-decide**, which routes crossover jobs to manual review. Never apply to crossover jobs automatically.

## Configure boards
Edit `<root>/boards.json`. During setup, ask which companies the user wants to watch and find the public board identifier in each company's career URL.
- Greenhouse: `greenhouse` entry `"<board>"`, from a Greenhouse career page.
- Lever: `lever` entry `"<company>"`.
- Ashby: `ashby` entry `"<organization>"`.
- SmartRecruiters: `smartrecruiters` entry `"<company>"`. An unknown company can return an empty list.
- Workday: entry `["<host>", "<tenant>", "<site>"]`, taken from the exact public career URL.

Put boards into `live`, or into `candidates` to test them with `--all`. An empty company list is valid; open boards can still return jobs.
Open boards are RemoteOK, Remotive, Jobicy, Arbeitnow, Himalayas, and We Work Remotely. To limit them, add an `open_boards` list to `boards.json`. Optional `weworkremotely_feeds` sets the RSS feeds.

Company slugs may differ from displayed company names; check the URL before submitting to avoid duplicate applications. If a board blocks access, record the failure in the run summary and continue with other sources. Do not repeatedly probe blocked sites.

This skill only reads public data. It does not create accounts, apply, or use a browser.

## End-of-run summary
End every scan with a plain-text summary containing: **found**, **applied**, **skipped with reasons**, **manual-review leads**, **sign-in blocks**, and **resume gaps**. Include source outages when relevant.
