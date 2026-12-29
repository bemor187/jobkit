---
name: jobkit-profile-check
description: Use this when checking whether the master profile and the user's Indeed, LinkedIn, or Glassdoor profiles are complete, whether their skills are filled in correctly, or when confirming that jobs whose skills overlap the user's verified skills are logged.
---

# Profile completeness and skill-crossover checks

## Workspace
The default workspace is `/workspace/job-search`; call it `<root>`. Scripts live in `<root>/tools/`. Pass `--root <path>` to use another workspace. These checks only read and report. They never edit a profile, sign in, submit, or contact anyone.

## When to run
- After setup is finished or updated, and whenever the user asks whether their profiles are complete.
- After the user edits a job-board profile, or after you update a board profile for them.
- At the end of each scan, to confirm skill-crossover jobs were logged (see "Skill crossover" below).
- Periodically, for example weekly, because board profiles and snapshots go stale. A snapshot older than 30 days is flagged (`--stale-days` changes this).

## 1. Capture board profile snapshots
The check compares each job-board profile with the master profile. Board pages are read in the browser, and what they show is saved as one JSON snapshot per platform:

| Platform | Snapshot file | Checked when |
|---|---|---|
| Indeed | `<root>/profiles/indeed.json` | `indeed` is in `preferences.platforms`, or the Indeed account is connected |
| LinkedIn | `<root>/profiles/linkedin.json` | `linkedin` is in `preferences.platforms`, or the LinkedIn account is connected |
| Glassdoor | `<root>/profiles/glassdoor.json` | `glassdoor` is in `preferences.platforms`, or the Glassdoor account is connected |

If `preferences.platforms` is not set yet, Indeed and LinkedIn are checked.

Snapshot format (one JSON object):
```json
{
  "platform": "linkedin",
  "checked_at": "2026-12-29T11:40:00-05:00",
  "headline": "Headline shown under the name",
  "summary": "About / summary text",
  "work_history": [{"title": "", "company": "", "location": "", "start": "", "end": "", "description": ""}],
  "education": [{"school": "", "degree": "", "field": "", "start": "", "end": ""}],
  "skills": ["skill one", "skill two"],
  "certifications": [{"name": "", "issuer": "", "date": ""}],
  "location": "",
  "preferences": {"job_titles": [], "job_types": [], "locations": [], "remote": null, "min_pay": "", "open_to_work": null},
  "resume_uploaded": true,
  "visibility": "public | recruiters | private | unknown",
  "source_url": "optional: the page that was read",
  "notes": "optional: anything that could not be seen"
}
```
Rules for snapshots:
- Record only what the page actually shows. Use `""`, `[]`, or `null` for something the page shows as empty.
- Leave a key out only if you could not see that part of the page. A missing key is reported as "not captured", never as complete. Do not guess.
- Expand collapsed sections ("Show all", "See more") before recording skills, experience, and education, so the list is complete. If a list could not be fully expanded, say so in `notes`.
- `skills` may also hold objects such as `{"name": "Excel"}`. `certifications` may be plain strings.
- Do not copy private details that are not part of the profile (passwords, full street address, identification numbers).

How to capture, per platform:
- **LinkedIn.** The user must be signed in. Open the user's own profile (`https://www.linkedin.com/in/me/`). Record the headline, the About section, Experience, Education, Licenses & certifications, and Skills (open the Skills details page to see all skills). Check Settings for profile visibility, and Open to Work for job preferences. `resume_uploaded` is usually `null` on LinkedIn unless a resume is visible; record what you see.
- **Indeed.** The user must be signed in. Open the Indeed profile page (Profile, from the account menu). Record the headline, summary, work experience, education, skills, certifications and licenses, location, job preferences, whether a resume is uploaded, and whether the profile is visible to employers or private.
- **Glassdoor.** Only if enabled. Glassdoor profiles often reuse the Indeed account. Record the same fields where they are shown.

Blocks and sign-in walls:
- If a site shows a sign-in page, ask the user to sign in themselves. Never type or read their password.
- If a site shows a CAPTCHA, bot check, 403, or "unusual activity" page, stop on that site. Do not retry in a loop, switch user agents, or try another route around it. Tell the user, and leave that platform's snapshot absent so the check reports "not checked yet".
- For Indeed and Glassdoor, the scan backoff also applies: check `python3 <root>/tools/source_blocks.py status indeed` before opening the site, and record a block with `source_blocks.py record indeed blocked`.
- If the user prefers, they can paste or screenshot their profile contents, and you save the snapshot from that.

## 2. Run the completeness check
```bash
python3 <root>/tools/profile_check.py --root <root>
python3 <root>/tools/profile_check.py --root <root> --json
python3 <root>/tools/profile_check.py --root <root> --platform indeed --platform linkedin
```
Exit code 0 means every checked profile is complete. Exit code 1 means something is missing, weak, inconsistent, conflicting, or not checked yet.

What it checks:
- **Master profile** (`master_resume.md` and `standard_answers.json`): TODO placeholders, contact details, summary, each role's employer, title, dates, and duties, skills and `education.skill_years` (including skills listed in one but not the other), education, certifications, never_claim and needs_confirmation answers, location and pay basics, target roles, platforms, and whether the user confirmed the profile.
- **Each enabled board profile**: headline, summary, work history (verified roles missing from the board, and board roles not in the master profile), education, certifications, location, job preferences, resume uploaded, visibility, snapshot age, and missing snapshot fields.
- **Skills on each board**: verified skills missing from the board, board skills not verified in the master profile, and any `never_claim` or `needs_confirmation` term that appears on the board (skills, headline, summary, experience, certifications).
- A board with no snapshot is **"not checked yet"**, never complete.

Verified skills are the keys of `education.skill_years` plus the skills in the resume Skills section, minus anything on `never_claim` or `needs_confirmation`.

Suggestions use only verified facts. When the master profile has the fact (a verified skill, role, summary, school, or certification), the suggestion names it. When the user has to supply or decide something, the suggestion is a question, and the report ends with a numbered list of questions to ask the user. Never add a skill, job, or credential to any profile unless the user confirms it, and never edit a board profile without the user's approval.

Report to the user in plain language: each profile's status, what is missing, the suggested fix, and the questions. Ask the questions; do not answer them yourself.

## 3. Skill crossover
Jobs whose titles do not match a category's keywords can still fit the user when the description asks for their verified skills. These are skill-crossover jobs. They are routed to manual review instead of being dropped.

Where jobs were dropped before:
- `bulk_triage.py` skipped every card whose title matched no category keyword or category keyword.
- `ats_scan.py` kept only cards whose title matched a keyword (and whose location was acceptable).
- `prefilter_fresh.py`, `indeed_scan.py collect`, `linkedin_scan.py`, and `parse_alerts.py` drop only jobs already logged or duplicated, not by title. LinkedIn and Indeed searches are built from the keywords, so off-keyword titles appear only when the board returns them anyway.

What happens now:
1. `ats_scan.py` also keeps an off-keyword card when its location is acceptable, no exclusion applies, and its text overlaps enough verified skills (or it has no description yet).
2. `bulk_triage.py` sends an off-keyword card to candidates when it overlaps at least `min_overlap` verified skills, or when it has no description yet (marked pending). If a hard rule already skips it (excluded title term or company, dealbreaker, location, pay below floor, closed), it stays skipped.
3. Fetch descriptions for candidates, including pending crossover cards. For LinkedIn: `python3 <root>/tools/linkedin_details.py --cards <run>/candidates.json --out <run>/detailed.json`, then replace those cards in `fresh.json`.
4. `score_decide.py` rechecks every off-keyword card:
   - enough overlap: `manual_review`, with a reason starting `skill crossover:` and listing the overlapping skills, even if the judgment said `to_apply`. A reviewer's `skipped` is kept.
   - description present, not enough overlap: `skipped`.
   - still no description and not skipped by a hard rule: not decided and not logged. It is written to `<decisions stem>.crossover_deferred.json` so a later run can check it after the description is fetched.
   - Crossover cards need no hand-written judgment.
5. `bulk_append.py` logs decisions once, using the existing duplicate checks.
6. `run_summary.py` adds the crossover count, the crossover jobs in manual review, off-keyword jobs with skill overlap that were skipped, and crossover jobs not checked yet.

Configuration, optional, in each `job_configs/<category>.json`:
```json
"skill_crossover": {"enabled": true, "min_overlap": 2}
```
Matching is whole-word and case-insensitive, so "Excel" does not match "Excellent".

Descriptions at scan time:
- **LinkedIn search results** have no description. Run `linkedin_details.py` on candidates. If LinkedIn blocks the details request, the card stays deferred and unlogged; try again later or use the alert email.
- **Indeed guest results** may have no description or only a snippet, and Indeed often blocks guest access. Save the description when the posting can be opened normally. Otherwise rely on Indeed alert emails, and open the posting from the alert link only if it loads normally.
- **Alert emails** usually contain only a snippet. `parse_alerts.py` does not extract descriptions. Open the posting normally to get the description; otherwise the job stays deferred.
- **ATS boards**: Greenhouse, Lever, Ashby, and the open boards include descriptions. SmartRecruiters and Workday listings do not; open the posting URL normally to get the description, and save it on the card.
- Never bypass a block to get a description.

Crossover jobs are leads for the user to review. Never apply to them automatically.
