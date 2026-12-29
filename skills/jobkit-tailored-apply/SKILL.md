---
name: jobkit-tailored-apply
description: Use this when preparing or submitting a tailored job application on Indeed, LinkedIn, or an employer site.
---

# Tailored job application

## Workspace
The default workspace is `/workspace/job-search`; call it `<root>`. On first run, follow **jobkit-setup**, which initializes `<root>` and copies all scripts into `<root>/tools/`. If this skill's scripts are missing from an existing workspace, rerun the setup initializer; it preserves user data.
Installed scripts detect their workspace automatically. To use another location, pass `--root <path>` or set `JOBBOT_ROOT`. Run `python3 <root>/tools/validate_setup.py --root <root>` before starting. If setup is incomplete, stop and finish onboarding.
Create runs in `<root>/runs/YYYY-MM-DD_HHMM/`. The user's facts and preferences live only in the workspace, never in the shared skill.

## 1. Check eligibility and duplicates
Only apply to jobs the user approved individually, or jobs covered by the user's standing `auto_apply` authorization. Automatic applications require a `to_apply` decision at or above the category threshold and compliance with every hard rule. Manual-review jobs, including skill-crossover jobs, need the user's approval for that specific job. Respect the daily application limit.
```bash
python3 <root>/tools/log.py check "<job-url>"
python3 <root>/tools/log.py check "<company>|<title>"
python3 <root>/tools/log.py preapply --url "<job-url>" --company "<company>" --title "<title>"
```
Earlier rows such as `to_apply`, `manual_review`, `package_ready`, or a blocked attempt do not by themselves mean the job was submitted. Stop if any row says `applied`, or if the tool reports a possible duplicate. Never apply twice.

## 2. Prepare the package
1. Read `<root>/master_resume.md` and `<root>/standard_answers.json`. Never edit the master profile during an application.
2. Read the current posting. Confirm it is still open. If it requires anything uncertain, ask the user.
3. Write a custom resume and a custom cover letter for this job as Markdown drafts in the run directory. Select and reorder only verified facts. Never invent experience, employers, metrics, credentials, or years, and never change dates or titles.
4. Do not use anything in `education.never_claim` or `education.needs_confirmation`. Respect physical limits and keep sensitive screening answers out of the documents.
5. Build the files:
   ```bash
   python3 <root>/tools/build_package.py --decisions <run>/decisions.json --id "<job-id>" --resume <run>/resume.md --cover <run>/cover.md
   ```
   Add `--user-approved` only if the user approved this specific job despite manual review. The tool creates `<root>/applications/<company>_<role>_<date>/` with uniquely named PDFs and `notes.md`, and logs `package_ready`.
6. Check both PDFs visually or with `pdftotext`. The built-in PDF writer supports Western European characters; for other scripts, render the saved HTML with an installed Unicode-capable PDF renderer and verify the result. If a restricted term appears only because the cover letter honestly describes a gap, remove that mention or ask the user how to phrase it.

## 3. Apply
Use one browser session at a time and handle one job at a time.
1. Verify the signed-in account matches the account recorded during setup. If signed out, or if verification or a CAPTCHA appears, hand the session to the user and log `blocked_login` or `blocked_captcha`.
2. Choose Indeed Apply, LinkedIn Easy Apply, or the employer's application site as appropriate. Create an employer account only if the user authorized account creation, using `preferences.employer_account_email` (ask the user and record it if it is empty). Use the vault to generate and store passwords; never read, type, or reveal passwords yourself.
3. Upload the unique tailored resume and check the exact filename on the review page.
4. Supply the new cover letter. Replace any prefilled text left over from another application. If the form has no cover-letter field, note that in `notes.md`.
5. Answer screening questions only from saved answers. Fill dates according to `preferences.date_rule`. Enter desired pay according to the user's compensation settings.
6. For any unknown, new, or ambiguous question, stop before submitting. Ask the user the question verbatim. Save the answer to `additional_answers` only if the user says it can be reused.
7. Follow the user's preferences for EEO questions, AI-processing consent, contact preferences, SMS, and future opportunities. Hand requests for signatures, binding agreements, or sensitive identifiers to the user unless they have explicitly authorized that specific action. Never enter government identification numbers, bank details, or birthdates.
8. Recheck `log.py preapply` immediately before submitting. If the user wants review before submission, show them the completed form and wait.
9. Submit and look for a visible confirmation. Do not retry automatically if it is unclear whether submission succeeded; check the account's application history or ask the user first.

## 4. Record the result
After seeing confirmation, save a screenshot in the application folder and append:
```bash
python3 <root>/tools/log.py --confirmation "<confirmation text>" append <platform> <category> "<title>" "<company>" "<location>" "<url>" <score> applied "<package folder and attachments>"
```
For other outcomes, append `blocked_login`, `blocked_captcha`, or `blocked` with the reason. Report each job as submitted, stopped with questions, blocked, needs login, or missing file, and list the attachments sent.
