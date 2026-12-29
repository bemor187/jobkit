---
name: jobkit-linkedin-scan
description: Use this when searching LinkedIn public job listings without logging in.
---

# LinkedIn guest job scan

## Workspace
The default workspace is `/workspace/job-search`; call it `<root>`. On first run, follow **jobkit-setup**, which initializes `<root>` and copies all scripts into `<root>/tools/`. If this skill's scripts are missing from an existing workspace, rerun the setup initializer; it preserves user data.
Installed scripts detect their workspace automatically. To use another location, pass `--root <path>` or set `JOBBOT_ROOT`. Run `python3 <root>/tools/validate_setup.py --root <root>` before starting. If setup is incomplete, stop and finish onboarding.
Create runs in `<root>/runs/YYYY-MM-DD_HHMM/`. The user's facts and preferences live only in the workspace, never in the shared skill.

## Steps
1. Run the search. Keywords, locations, radius, and time window come from active `<root>/job_configs/*.json`:
   ```bash
   python3 <root>/tools/linkedin_scan.py --out <run>
   ```
   Writes `li.json` with all results and `new.json` without jobs already in the application log. Optional `--prev <previous-run>/li.json` also excludes jobs from a previous scan; normally rely on the application log.
2. HTTP 429 responses are retried with backoff. If the site remains blocked, the script saves progress, writes partial results, and exits with 3. Continue with the partial results and rerun the same command later to resume. If LinkedIn stays blocked, use LinkedIn alert emails through **jobkit-email-alerts**.
3. Filter `new.json` with **jobkit-score-decide** to get candidates, then fetch details:
   ```bash
   python3 <root>/tools/linkedin_details.py --cards <run>/candidates.json --out <run>/detailed.json
   ```
4. Replace the corresponding cards in `<run>/fresh.json` with the detailed cards, keeping the same IDs. Mark closed jobs skipped. Verify that jobs returned by a remote search are actually remote and available in the user's region.
5. Continue **jobkit-score-decide**.

If markup changes, update the shared parser. Search cards use `base-search-card__title`, `base-search-card__subtitle`, `job-search-card__location`, and `job-search-card__salary-info`. Details use `show-more-less-html__markup`, `description__job-criteria-text`, and `compensation__salary`.

Never apply, message recruiters, sign in, or invent salary or posting dates in this skill.

## End-of-run summary
End every scan with a plain-text summary containing: **found**, **applied**, **skipped with reasons**, **manual-review leads**, **sign-in blocks**, and **resume gaps**. Include source outages when relevant.
