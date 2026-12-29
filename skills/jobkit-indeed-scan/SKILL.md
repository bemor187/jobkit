---
name: jobkit-indeed-scan
description: Use this when searching Indeed for jobs without submitting applications.
---

# Indeed job scan

## Workspace
The default workspace is `/workspace/job-search`; call it `<root>`. On first run, follow **jobkit-setup**, which initializes `<root>` and copies all scripts into `<root>/tools/`. If this skill's scripts are missing from an existing workspace, rerun the setup initializer; it preserves user data.
Installed scripts detect their workspace automatically. To use another location, pass `--root <path>` or set `JOBBOT_ROOT`. Run `python3 <root>/tools/validate_setup.py --root <root>` before starting. If setup is incomplete, stop and finish onboarding.
Create runs in `<root>/runs/YYYY-MM-DD_HHMM/`. The user's facts and preferences live only in the workspace, never in the shared skill.

Indeed often blocks guest searches from cloud computers. Use **jobkit-email-alerts** as the primary source for Indeed jobs. Use this guest scan only when the user wants a direct search and the source is available.

## Blocked-source backoff
```bash
python3 <root>/tools/source_blocks.py status indeed
python3 <root>/tools/source_blocks.py record indeed blocked
python3 <root>/tools/source_blocks.py record indeed success
```
Check status before probing. Exit code 3 means the source is paused; skip it and continue with other sources. After a successful probe, record success, which resets the counter. After a 403, CAPTCHA, or bot wall, record blocked and stop probing that source for this run. Three consecutive blocks pause it for seven days. When the pause expires, try once; another block pauses it for another seven days. The same commands work for `glassdoor`. Mention a new pause once in the summary.

## Steps
1. Generate searches from active category configs:
   ```bash
   python3 <root>/tools/indeed_scan.py queries --out <run>/indeed_queries.json --days 1
   ```
2. Open the generated searches as a guest. Save visible results to a JSON list with `title`, `company`, `location`, `salary`, `url`, and `description` when available.
3. Normalize and deduplicate:
   ```bash
   python3 <root>/tools/indeed_scan.py collect --cards <run>/captured.json --out <run>/indeed_scan.json
   ```
   This keeps valid Indeed job identifiers, writes the canonical `https://www.indeed.com/viewjob?jk=...` URL, drops previously logged jobs, and creates a Markdown list beside the JSON.
4. On a block, record it and switch to email alerts. Do not try to bypass the block. Do not create an automated Glassdoor scraper.
5. Hand `indeed_scan.json` to **jobkit-score-decide**. If you want separate Indeed files, use `indeed_decisions.json` as the decisions output.

This skill does not apply, sign in, or create accounts.

## End-of-run summary
End every scan with a plain-text summary containing: **found**, **applied**, **skipped with reasons**, **manual-review leads**, **sign-in blocks**, and **resume gaps**. Include source outages when relevant.
