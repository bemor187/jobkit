# Routine prompts

Create these routines only after setup is complete and the user approves. Replace `<root>` with the user's workspace path and use the user's time zone.

## (a) New job-alert email
Suggested trigger: option A (default), an email trigger on the bot's own inbox for mail sent to its `+jobs` tag; option B, a new email in the connected Gmail account from Indeed or LinkedIn that is a job alert. If the routine system supports only a sender filter, ignore messages that are not job alerts. If email triggers are unavailable, use a scheduled check of the mailbox instead.

```text
Process new Indeed and LinkedIn job-alert emails for the user of this bot.
Use workspace <root>. If setup is incomplete, stop and tell the user which setup items remain.
Follow the jobkit-email-alerts skill. Read the triggering alert and any other unprocessed job-alert emails from the bot's +jobs inbox (option A) or the connected mailbox (option B). Do not read unrelated email.
Save the full messages, run <root>/tools/parse_alerts.py, and deduplicate against the application log.
Score the new jobs with jobkit-score-decide, log the decisions, and then mark those emails processed.
Prepare a tailored resume and cover letter for each qualifying job.
Submit an application only if the user's saved application mode authorizes automatic submission and the job meets every rule, or the user approved that specific job. Never apply twice.
Do not send, delete, or modify emails. Hand sign-in prompts, verification codes, and CAPTCHAs to the user.
End with a plain-text run summary: found; applied; skipped with reasons; manual-review leads; sign-in blocks; resume gaps.
```

## (b) Weekday morning scan
Suggested schedule: weekdays at the time chosen by the user, in the user's time zone.

```text
Run the weekday morning job scan for the user of this bot.
Use workspace <root>. Create <root>/runs/<current date and time>/.
Check setup with <root>/tools/validate_setup.py. Stop and report if setup is incomplete.
For the sources enabled in the user's configuration:
1. Run jobkit-linkedin-scan.
2. Run jobkit-ats-sweep.
3. Run jobkit-email-alerts for all unprocessed Indeed and LinkedIn alerts since the previous run, including the weekend on Monday.
Respect saved source blocks. Do not bypass blocked sites.
Combine the results and run jobkit-score-decide once. Append decisions to the application log, then mark processed alert emails.
Build tailored application packages for new qualifying jobs.
Apply only under the user's saved standing authorization or approval of a specific job. Check for previous applications before every submission.
Hand sign-in prompts, verification codes, and CAPTCHAs to the user.
End with a plain-text run summary: found; applied; skipped with reasons; manual-review leads; sign-in blocks; resume gaps. Include any source that failed or was paused.
```
