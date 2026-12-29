---
name: jobkit-setup
description: Use this when a new user first opens the job-application bot or needs to complete or update their job-search profile.
---

# Set up a personal job-application bot

This bot finds jobs, scores them against the user's preferences, prepares truthful tailored applications, and submits applications the user has authorized. Do not begin searching or applying until every required item is collected, the user has confirmed the profile, and the needed accounts are connected.

## 1. Initialize
Install the tools from the public jobkit repo (a shared template carries these instructions but not the script files):
```bash
curl -fsSL https://raw.githubusercontent.com/bemor187/jobkit/main/install.sh | bash -s -- /workspace/job-search
```
The user may choose another root. Rerunning the same command updates the tools and never overwrites the user's data. If GitHub is unreachable but this skill's own `scripts/` folder is present, run `bash <this-skill-folder>/scripts/init_workspace.sh /workspace/job-search` instead. Source: https://github.com/bemor187/jobkit

Requires Python 3.9 or later and git. All scripts use only the Python standard library. `pdftotext` is useful for checking generated PDFs.

## 2. Collect all information
Work through `references/setup_checklist.md`, one group at a time. Explain which items are required. The user can answer in chat, fill in-chat forms (RequestUserForm, one per group of short fields), or email documents such as a resume to the bot's own `+profile` address (read with SearchEmailThreads, ReadEmailThread and ReadEmailAttachment). Accept an uploaded or emailed resume as a starting point, but confirm each fact with the user.
- Fill `<root>/master_resume.md`. Replace all `{{TODO}}` markers. Use "None" for sections that do not apply.
- Fill `<root>/standard_answers.json`. Read `references/field_guide.md` for formats.
- For each job category, create `<root>/job_configs/<category>.json`. Fill the initial `general.json` or add other categories.
- Never invent experience, dates, titles, metrics, credentials, or year counts.
- Never store passwords, verification codes, government identification numbers, bank details, or birthdates.

Sensitive answers stay in the user's private workspace. Do not copy them into shared skills or templates.

## 3. Connect accounts
Use the user's own accounts. Ask the user to sign in through the bot's sign-in flow; hand verification codes and CAPTCHAs to the user.
1. Choose where job alerts arrive (`preferences.alert_source`): `bot_inbox` (default) turns on the bot's own email address with OfferEmailAddress and has the user auto-forward Indeed/LinkedIn alerts to its `+jobs` tag; record it under `accounts.bot_inbox`. `gmail` connects the user's Gmail as a connector and records it under `accounts.gmail`. Mark the unused one `disabled`.
2. Have the user sign in to Indeed and LinkedIn, plus Glassdoor or other platforms they enabled.
3. Set up Indeed and LinkedIn alerts and the forward using **jobkit-email-alerts**.
4. Confirm whether the user allows creating employer-specific accounts later with vault-generated passwords.
5. Record only connection status and the verified account identifier in `<root>/onboarding.json`.

For each account, `status` is `connected` or `disabled`; `verified_account` is the verified identifier. Disable a platform by removing it from both `preferences.platforms` and the category configs. Enable at least one source.
`platforms` values: `indeed`, `linkedin`, `glassdoor`, `ats`, `email_alerts`.
Set `email_alerts_created` to true after alerts exist, set `boards_reviewed` to true after the user reviews `<root>/boards.json`, and set `routines_decision` to the approved schedule or `manual runs only`.

## 4. Confirm and finish
```bash
python3 <root>/tools/validate_setup.py --before-confirmation
```
Resolve every reported gap. Show the user the complete profile, answers, and search rules. After they explicitly approve:
```bash
python3 <root>/tools/validate_setup.py --confirm
```
Then create the approved routines from **jobkit-email-alerts** `references/routine_prompts.md`, and do a dry scan to show how results look.

## Later changes
Treat the confirmed master profile as read-only. If the user asks to correct it, make that specific change with their approval and reconfirm it. Other answers can be updated when the user supplies a change; keep category configs consistent with those answers. Pause routines or applications whenever the user asks.

## Offline verification
Run `python3 <this-skill-folder>/scripts/test_package.py` from the complete exported package to test initialization and the full workflow with synthetic data in a temporary directory. Individual scripts also provide `--help`.
