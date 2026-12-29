# Field guide

## Standard answers
- `null` means unanswered. Do not treat it as "no".
- Use `"yes"` or `"no"` for yes/no questions. Consent fields accept `"yes"`, `"no"`, `"decline"`, or `"ask"`.
- Use `"none"` when a text field does not apply, and `[]` when a list is empty.
- Use numbers without currency symbols for pay, radius, and limits.
- `identity.timezone`: an IANA name such as `"Europe/Berlin"` or `"UTC"`.
- `identity.links`: an object such as `{"portfolio": "https://example.com/portfolio"}`, or `{}`.
- `education.skill_years`: an object mapping each verified skill to a number of years, such as `{"inventory management": 4}`. Only record years the user confirms.
- `education.never_claim`: a list of terms that must never be claimed. `education.needs_confirmation`: uncertain terms that also must not be claimed.
- `privacy.eeo`: `"decline"`, or an object with separate answers for gender, race, ethnicity, veteran status, disability, sexual orientation, transgender status, and pronouns.
- `preferences.application_mode`: `"review_each"` (ask before every submission) or `"auto_apply"` (standing authorization for jobs meeting every rule).
- `preferences.alert_source` is `bot_inbox` (alerts forwarded to the bot's own address, tagged `+jobs`) or `gmail` (a connected Gmail). Record the matching account in `onboarding.json` under `accounts.bot_inbox` or `accounts.gmail`; the other may be `disabled`.
- `preferences.employer_account_email`: the email address to use when creating or signing in to employer-site (ATS) accounts. It may be the same as `identity.email`. Collect it before creating any employer account. An empty value does not block existing workspaces created before this field was added.
- Users may also email setup documents (resume, certificates) to the bot's `+profile` address; confirm every fact taken from them.
- If the user does not use email alerts, put their application email in `preferences.alert_email` and record that alerts are disabled.
- `additional_answers`: reusable answers to later screening questions, stored as objects with `question`, `answer`, and `reusable: true`.

The complete list of types is in `answer_schema.json`.

## Category configuration
Each active file in `job_configs/` is one search category. Set `active` to `false` to pause a category.
- `keywords`: terms used to search. `category_keywords`: additional equivalent title terms used only for matching.
- `exclude_keywords`: title terms that always exclude a job. `excluded_companies`: companies to skip.
- Matching is case-insensitive and matches whole phrases, not regular expressions.
- `locations`: places to search locally, for example a city and region.
- `local_areas`: every city, town, or alias within the commute radius. The tools do not calculate geographic distance themselves.
- `radius_miles`: search radius for local queries.
- `local_enabled`, `onsite_enabled`, `hybrid_enabled`: booleans.
- `remote.enabled`: boolean. `remote.allowed_regions`: countries or regions where the user can work remotely. `remote.accept_exact_locations`: exact location labels to treat as eligible remote work.
- `pay_floor`: `annual`, `hourly`, and three-letter `currency`. Copy values from standard answers unless this category differs.
- `hours_per_year`: used to annualize pay. `below_floor_action`, `crossing_floor_action`, and `unlisted_pay_action`: `skip`, `manual_review`, or `allow`.
- `min_auto_apply_score`: default `7.0`.
- `manual_review_triggers`: named rules for clearance, licenses, medical requirements, degrees, and custom conditions. Each has `enabled`, `action` (`skip` or `manual_review`), and a list of `terms`.
- `degree_rule.enabled`: set true if required degrees the user does not hold should be flagged.
- `experience_rule`: `years` (default 3), `action`, and `skills_lacking`. Terms from `never_claim` are also checked.
- `dealbreakers`: phrases in a title or description that cause the job to be skipped.
- `employment_types`: record accepted employment types; the reviewer checks postings against this list.
- `platforms`: enabled sources for this category.
- `skill_crossover`: optional object, default `{"enabled": true, "min_overlap": 2}`. Off-keyword jobs mentioning at least `min_overlap` distinct verified skills go to manual review. Set `enabled` to `false` to skip all off-keyword jobs as before.
- `linkedin_window`: `r86400` (1 day), `r259200` (3 days), or `r604800` (7 days).
- `scoring_weights`: non-negative weights summing to 1.

Copy the user's location and pay settings into every category. Keep company boards in `<root>/boards.json`.

## Job card format
All scanners pass a JSON list with:
`id`, `title`, `company`, `location`, `salary`, `url`, `platform`, and optionally `description`, `category`, `kw`, and `closed`.
Leave unknown values empty. Never invent pay or details.
