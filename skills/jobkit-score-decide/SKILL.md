---
name: jobkit-score-decide
description: Use this when a job scan has collected listings that need deduplication, scoring, logging, and application packages.
---

# Score, decide, and package jobs

## Workspace
The default workspace is `/workspace/job-search`; call it `<root>`. On first run, follow **jobkit-setup**, which initializes `<root>` and copies all scripts into `<root>/tools/`. If this skill's scripts are missing from an existing workspace, rerun the setup initializer; it preserves user data.
Installed scripts detect their workspace automatically. To use another location, pass `--root <path>` or set `JOBBOT_ROOT`. Run `python3 <root>/tools/validate_setup.py --root <root>` before starting. If setup is incomplete, stop and finish onboarding.
Create runs in `<root>/runs/YYYY-MM-DD_HHMM/`. The user's facts and preferences live only in the workspace, never in the shared skill.

## Steps
1. Load `<root>/master_resume.md`, `<root>/standard_answers.json`, and active `<root>/job_configs/*.json`. Set `RUN` to the current run directory.
2. Combine inputs and remove jobs already logged or duplicated across sources:
   ```bash
   python3 <root>/tools/prefilter_fresh.py --cards <run>/a.json <run>/b.json --out <run>/fresh.json
   ```
   Matching uses canonical job URLs, Indeed and LinkedIn job IDs, and exact normalized company plus title.
3. Apply automatic filters:
   ```bash
   python3 <root>/tools/bulk_triage.py --cards <run>/fresh.json --out <run>/judgments.json --candidates <run>/candidates.json
   ```
4. Fetch full descriptions for candidates when missing. For LinkedIn, use **jobkit-linkedin-scan**. Save enriched cards back to `fresh.json`, preserving IDs, so scoring sees the descriptions.
5. For every candidate except skill-crossover and pending crossover cards (which are decided automatically), write a judgment and append it to the skipped judgments in `judgments.json`:
   ```json
   {"id":"job-id","category":"general","components":{"skill_match":8,"pay":7,"location":10,"entry_accessibility":8,"skill_stacking":7},"status":"to_apply","reason":"Verified skills match the main duties"}
   ```
   Score each component from 0 to 10 using the category's `scoring_guide`. Check the full description for clearance, licenses, degrees, experience, location restrictions, and user-specific dealbreakers. A preferred qualification is not the same as a required one.
6. Score:
   ```bash
   python3 <root>/tools/score_decide.py --cards <run>/fresh.json --judgments <run>/judgments.json --out <run>/decisions.json
   ```
   The script rechecks hard rules and the configured threshold. If an automatic manual-review finding is wrong after reading the posting, list its exact text in the judgment's `resolved_findings` and explain why in `reason`. Hard skips cannot be cleared this way. Adding `--auto` creates baseline judgments for cards without judgments; these always go to manual review unless skipped.
7. Decisions always contain `id`, `title`, `company`, `location`, `url`, `salary`, `category`, `components`, `score`, `status`, `reason`, `already_logged`, and `platform`. Status is `to_apply`, `manual_review`, or `skipped`.
8. Append decisions through the tool:
   ```bash
   python3 <root>/tools/bulk_append.py --decisions <run>/decisions.json --dry-run
   python3 <root>/tools/bulk_append.py --decisions <run>/decisions.json
   ```
9. For each new `to_apply` job, prepare a package with **jobkit-tailored-apply**. This scoring skill itself never submits, signs in, creates accounts, or contacts anyone.
10. Save run notes as JSON with lists `sign_in_blocks`, `resume_gaps`, and `source_notes`, then write the summary:
   ```bash
   python3 <root>/tools/run_summary.py --decisions <run>/decisions.json --notes <run>/summary_notes.json --out <run>/run_summary.md
   ```

## Skill crossover and deferred jobs
`tools/skill_crossover.py` compares off-keyword titles and descriptions with the user's verified skills, using whole-word, case-insensitive matching. Verified skills come from `education.skill_years` and the master resume's Skills section, excluding `never_claim` and `needs_confirmation`. Each category may set `"skill_crossover": {"enabled": true, "min_overlap": 2}`; those are the defaults. Set `enabled` to `false` to skip every off-keyword job as before.

1. `ats_scan.py` keeps such jobs when the location is acceptable and no exclusion or hard rule rejects them, and prints `crossover candidates kept N`.
2. `bulk_triage.py` sends off-keyword cards with enough overlap (crossover) or no description yet (pending) to candidates with a review note. Hard rules still skip jobs: excluded titles or companies, dealbreakers, location, pay below the floor, and closed postings.
3. Fetch descriptions for pending candidates too. For LinkedIn, run `linkedin_details.py` on candidates. For other sources, open the posting normally and save its description on the card. Never bypass a block.
4. `score_decide.py` rechecks every off-keyword card:
   - **Crossover:** `manual_review`, with a reason starting `skill crossover:` that lists the overlapping skills, and a `"skill_crossover": [...]` field, even if the judgment says `to_apply`. A reviewer's `skipped` stays skipped. Hard rules and the score threshold still win, and the skipped decision notes the overlap.
   - **No overlap:** a description exists but has too few matching skills; `skipped`.
   - **Pending:** no description and no hard skip; the card is neither decided nor logged. It is written to `<decisions stem>.crossover_deferred.json`, or to `--deferred-out <file>`.
5. Recheck deferred jobs in a later run: add the description to the saved card and pass those cards through `prefilter_fresh.py` together with the new input, then triage and score them. Because they were never logged, they will not be dropped as duplicates.
6. Append decisions with `bulk_append.py` as usual; it logs each crossover decision once. Never log deferred jobs as skipped just because the description is missing.
7. `run_summary.py` reports crossover jobs (in manual review or skipped after review), overlapping jobs skipped by rules or the reviewer, and deferred jobs not checked yet. It reads the deferred file beside each decisions file; pass `--deferred <file>` for a custom location.

Crossover jobs are manual-review leads. Never apply to them automatically; apply only if the user approves that specific job. Use **jobkit-profile-check** to compare profiles and verified skills.

## Rules
- The application log is append-only. Never hand-edit or delete rows.
- A previously logged job may still be waiting for action. Review its latest status; do not create a duplicate application.
- Unknown pay remains unknown. Do not infer it.
- Fix shared scripts in `<root>/tools/` if a source changes format, rather than creating one-off copies.

## End-of-run summary
End every scan with a plain-text summary containing: **found**, **applied**, **skipped with reasons**, **manual-review leads**, **sign-in blocks**, and **resume gaps**. Include skill-crossover and deferred counts, and source outages when relevant.
