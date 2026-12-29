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
Work through `references/setup_checklist.md`, one group at a time. Explain which items are required. The user can answer in chat, answer setup question cards (`tools/setup_cards.py next` / `apply`, sending `card` results with SendQuestion and showing `chat` results as the numbered list that `next` prints), or email documents such as a resume to the bot's own `+profile` address (read with SearchEmailThreads, ReadEmailThread and ReadEmailAttachment). RequestUserForm must not be used for setup answers, because the values it collects are never returned to the bot. Use `tools/setup_cards.py status` to see which cards and required fields remain. Skipped card questions are not asked again automatically; ask them in chat or run `reset` to offer them again.

Run these commands in order as needed (add `--root <root>` for another location):
```bash
python3 <root>/tools/setup_cards.py next
python3 <root>/tools/setup_cards.py apply -
python3 <root>/tools/setup_cards.py status
python3 <root>/tools/setup_cards.py reset
```
`apply` reads the user's reply from a file, or from standard input with `-`, and saves it through `tools/import_form.py`. Save the reply to a file inside `<root>/inbox/` rather than putting user text into a shell command. Add `--dry-run` to `apply` to preview. On an ambiguous reply it writes nothing; ask for `key: value` lines. Confirmed answers given directly in chat, or taken from an uploaded or emailed resume, can also be saved as a JSON object with `tools/import_form.py`. Neither tool confirms the profile. Accept an uploaded or emailed resume as a starting point, but confirm each fact with the user.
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
4. Record the email to use for employer-specific accounts in `preferences.employer_account_email`, and confirm whether the user allows creating those accounts later with vault-generated passwords.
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
After confirmation, and after later profile changes, load **jobkit-profile-check**. Compare the master profile with each enabled job-board profile using `python3 <root>/tools/profile_check.py --root <root>`, and suggest improvements. Change a board profile only with the user's approval.
Then create the approved routines from **jobkit-email-alerts** `references/routine_prompts.md`, and do a dry scan to show how results look.

## Later changes
Treat the confirmed master profile as read-only. If the user asks to correct it, make that specific change with their approval and reconfirm it. Other answers can be updated when the user supplies a change; keep category configs consistent with those answers. Pause routines or applications whenever the user asks.

## Offline verification
Run `python3 <this-skill-folder>/scripts/test_package.py` from the complete exported package to test initialization and the full workflow with synthetic data in a temporary directory. Individual scripts also provide `--help`.
