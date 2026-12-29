# Setup checklist

Ask one group at a time and wait for the user's answers. The user may upload an existing resume; use it only to prefill facts, then confirm them. Record every answer in the new user's own workspace.

**Required** = must be answered before the first application (and before automated scanning). **Optional** = may remain unanswered until a form asks. An explicit answer such as `none`, `no`, `decline`, or an empty list is a completed answer. `null` means unanswered.

Never ask for or store passwords, one-time codes, Social Security or national ID numbers, bank details, or birthdates. The user enters these themselves.

## 1. Resume content

Save the completed profile as `<root>/master_resume.md`, based on `profile_template.md`.

| # | Question | Flag |
|---|---|---|
| R1 | Will you upload an existing resume or LinkedIn profile, or answer from scratch? | Required |
| R2 | What contact details and public links may appear on submitted documents? | Required |
| R3 | What short professional summary describes you? | Required |
| R4 | For every job: exact employer, title, location, employment type, start and end dates, responsibilities, verified achievements, reason for leaving, and whether the employer may be contacted. Include self-employment and concurrent roles. If there is no work history, say so. | Required |
| R5 | Which skills do you have, grouped by area, with verified years and proficiency? | Required |
| R6 | Which schools did you attend, with exact dates, fields of study, completion status, and credentials earned? | Required |
| R7 | Which certifications, licenses, and training do you hold, and when do they expire? | Required |
| R8 | What verified projects, publications, awards, volunteer work, military service, or other extras may be used? | Required |
| R9 | Which facts are confidential or must never appear in documents? | Required |
| R10 | Have you reviewed and confirmed the complete profile as accurate? | Required |

## 2. Identity and contact

Stored under `identity` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `identity.legal_first_name` | What is your legal first name? | Required |
| `identity.legal_middle_name` | What is your legal middle name, or should it be recorded as none? | Required |
| `identity.legal_last_name` | What is your legal last name? | Required |
| `identity.suffix` | Do you use a name suffix? | Optional |
| `identity.preferred_name` | What preferred name should appear on resumes and forms? | Required |
| `identity.previous_names` | Are there previous or alternate names an employer form might ask for? | Optional |
| `identity.email` | Which email should employers use to contact you? | Required |
| `identity.phone` | What phone number should go on applications, including country code? | Required |
| `identity.phone_type` | Is that phone mobile, home, or work? | Required |
| `identity.address_line1` | What is your street address? | Required |
| `identity.address_line2` | Do you have an apartment, unit, or other second address line? | Required |
| `identity.city` | What city do you live in? | Required |
| `identity.state` | What state, province, or region do you live in? | Required |
| `identity.postal_code` | What is your postal or ZIP code? | Required |
| `identity.country` | What country do you live in? | Required |
| `identity.timezone` | What is your IANA time zone (for scheduling and reports)? | Required |
| `identity.previous_addresses` | Are there previous addresses you want to provide if a form asks? | Optional |
| `identity.links` | Which public links may be shared: LinkedIn, GitHub, portfolio, showreel, personal website? Give an empty object if none. | Required |
| `identity.near_major_airport` | Do you live near a major airport, and which one? | Optional |

## 3. Work eligibility and legal status

Stored under `eligibility` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `eligibility.minimum_age_eligible` | Are you at least 18, or otherwise old enough for the jobs sought? Do not provide a birthdate. | Required |
| `eligibility.citizenship` | What is your citizenship or nationality for employment forms? | Required |
| `eligibility.authorized_countries` | In which countries are you legally authorized to work? | Required |
| `eligibility.work_authorization_details` | What type of work authorization do you have, and does it restrict employers or expire? Do not provide document numbers. | Required |
| `eligibility.requires_sponsorship_now` | Do you need employer sponsorship now? | Required |
| `eligibility.requires_sponsorship_future` | Will you need sponsorship in the future? | Required |
| `eligibility.export_control_status` | What is your status for export-control questions, such as being a U.S. person under ITAR/EAR? | Required |
| `eligibility.e_verify_consent` | May you authorize employment eligibility verification such as E-Verify? | Required |
| `eligibility.clearance` | What security clearance do you currently hold, if any? | Required |
| `eligibility.willing_to_obtain_clearance` | Are you willing to undergo a clearance or government security investigation? | Required |
| `eligibility.government_employment` | Have you worked for a government, held public office, or served in the military? | Required |

## 4. Compensation

Stored under `compensation` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `compensation.currency` | Which currency should be used for pay? | Required |
| `compensation.desired_annual` | What annual pay do you want entered on applications? | Required |
| `compensation.desired_hourly` | What hourly pay do you want entered for hourly or contract work? | Required |
| `compensation.floor_annual` | What is your absolute minimum annual pay? | Required |
| `compensation.floor_hourly` | What is your absolute minimum hourly pay? | Required |
| `compensation.hours_per_year` | How many paid hours per year should convert hourly pay to annual pay? | Required |
| `compensation.form_pay_rule` | On forms, should the bot enter your desired pay, or another stated rule? | Required |
| `compensation.current_pay_disclosure` | If asked for current or previous pay, what should the bot answer, or should it decline? | Required |
| `compensation.acceptable_pay_types` | Which compensation types do you accept: salary, hourly, contract, commission, equity? Are there conditions? | Required |
| `compensation.minimum_benefits` | Are there benefits or conditions you require? | Required |

## 5. Location, commuting, and travel

Stored under `location` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `location.home_base` | What city and region is the center of your job search? | Required |
| `location.local_radius_miles` | How far can you commute, in miles? Give 0 if you only want remote work. | Required |
| `location.max_commute_minutes` | What is your maximum one-way commute in minutes? | Required |
| `location.local_areas` | Which cities and towns fall within your commuting radius? | Required |
| `location.accept_remote` | Do you accept fully remote jobs? | Required |
| `location.remote_regions` | From which country or regions must remote jobs allow you to work? | Required |
| `location.accept_hybrid` | Do you accept hybrid jobs within your radius? | Required |
| `location.accept_onsite` | Do you accept onsite jobs within your radius? | Required |
| `location.willing_to_relocate` | Are you willing to relocate? | Required |
| `location.relocation_locations` | If willing to relocate, where, and is relocation assistance required? | Required |
| `location.max_travel_percent` | What maximum percentage of work travel do you accept? | Required |
| `location.overnight_travel` | Do you accept overnight or international travel? | Required |
| `location.drivers_license` | Do you have a valid driver's license? Include class and issuing region if yes, not the license number. | Required |
| `location.reliable_transportation` | Do you have reliable transportation, and can you drive for work or rent a car? | Required |
| `location.passport` | Do you have a valid passport? Give yes or no only. | Required |
| `location.travel_documents` | Do you have other travel identification, such as REAL ID, without sharing numbers? | Optional |

## 6. Availability and work conditions

Stored under `availability` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `availability.start_notice` | How much notice do you need before starting a new job? | Required |
| `availability.earliest_start_date` | Do you have a specific earliest start date, or is it based on notice only? | Required |
| `availability.employment_types` | Which employment types do you accept: full-time, part-time, contract, temporary, internship, freelance? | Required |
| `availability.available_days_hours` | Which days and hours can you work? | Required |
| `availability.shifts` | Which shifts can you work: day, evening, night, rotating, or split? | Required |
| `availability.weekends` | Can you work weekends? | Required |
| `availability.holidays` | Can you work holidays? | Required |
| `availability.overtime` | Can you work overtime or extended shifts? | Required |
| `availability.on_call` | Can you work on-call schedules? | Required |
| `availability.planned_time_off` | Do you have planned time off soon after a possible start? | Required |
| `availability.interview_availability` | When are you generally available for interviews? | Optional |
| `availability.work_environment` | Which work environments do you accept: office, home, shop, outdoors, field, heights, other? | Required |
| `availability.max_lift` | What is the maximum weight you can safely lift, including units? | Required |
| `availability.physical_capabilities` | Can you stand, walk, climb, wear protective equipment, and perform other physical duties? Describe limits. | Required |
| `availability.essential_functions` | Can you perform the essential functions of your target jobs, with or without reasonable accommodation? | Required |
| `availability.remote_setup` | Do you have the equipment, internet, and workspace for remote work? | Required |
| `availability.own_tools` | Do you have your own tools or equipment you would use at work? | Optional |

## 7. Employment history and conflicts

Stored under `history` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `history.currently_employed` | Are you currently employed? | Required |
| `history.previously_applied_or_worked` | Which employers have you previously worked for or applied to outside this bot? Include any that should not be contacted. | Required |
| `history.discharged_or_forced_to_resign` | Have you ever been discharged, terminated, or forced to resign? If yes, give the exact answer to use. | Required |
| `history.disciplinary_history` | Is there any disciplinary history you want disclosed if asked? | Required |
| `history.employment_gaps` | Are there employment gaps, and how should they be explained if asked? | Required |
| `history.contact_current_employer` | May prospective employers contact your current employer? | Required |
| `history.contact_previous_employers` | May prospective employers contact previous employers or supervisors? | Required |
| `history.non_compete` | Are you bound by a non-compete, non-solicit, confidentiality, or other restriction? | Required |
| `history.outside_business` | Do you run an outside business or hold another job that could conflict with new employment? | Required |
| `history.relatives_or_referrals` | Do you have relatives or personal connections at employers, or anyone referring you? | Required |
| `history.union` | Are you a union member, or do you have union requirements or preferences? | Optional |
| `history.references` | What references may be shared, with their permission? Give 'available upon request' or an empty list if none. | Required |
| `history.leadership` | Do you have supervisory, management, hiring, or coaching experience? Describe only verified experience. | Required |

## 8. Education, credentials, and skills

Stored under `education` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `education.highest_education` | What is your highest completed level of education? | Required |
| `education.degrees` | Which degrees, if any, have you completed? Give an empty list if none. | Required |
| `education.gpa` | Do you want to disclose a GPA, and what is it? | Optional |
| `education.licenses_certifications` | Which licenses and certifications do you hold, including issuing body and expiration? | Required |
| `education.willing_to_obtain_credentials` | Which additional licenses, certifications, or training are you willing to obtain? | Required |
| `education.languages` | Which languages do you speak, read, and write, and at what proficiency? | Required |
| `education.skill_years` | For each important skill, how many years of experience can you truthfully state? | Required |
| `education.never_claim` | Which skills, licenses, degrees, or other claims must the bot never make about you? Give an empty list only if there are none. | Required |
| `education.needs_confirmation` | Which facts are uncertain and must not be claimed until you confirm them? | Required |
| `education.total_years_experience` | How many total years of professional experience may the bot state? | Required |

## 9. Background checks and disclosures

Stored under `disclosures` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `disclosures.conviction_disclosure` | If an application asks about criminal convictions, what truthful answer should it give? You may say ask each time. | Required |
| `disclosures.conviction_details` | What exact wording, if any, should accompany that answer? | Required |
| `disclosures.background_check` | Do you consent to a pre-employment background check when applying? | Required |
| `disclosures.government_background_check` | Do you consent to a government background check? | Required |
| `disclosures.credit_check` | Do you consent to an employment credit check? | Required |
| `disclosures.drug_test` | Are you willing to take a pre-employment drug test? | Required |
| `disclosures.medical_exam` | Are you willing to take a job-required medical examination? | Required |
| `disclosures.driving_record_check` | Do you consent to a motor vehicle or driving-record check? | Required |
| `disclosures.conflict_of_interest` | Are there any other conflicts of interest an employer should know about? | Required |

## 10. Voluntary disclosures, consent, and communication

Stored under `privacy` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `privacy.eeo` | For voluntary demographic questions (gender, race, ethnicity, sexual orientation, transgender status, disability, veteran status, pronouns), should the bot decline all, or use specific answers? Give 'decline' or an object per question. | Required |
| `privacy.ai_processing_consent` | Do you consent to employers using AI to process or evaluate your application? | Required |
| `privacy.accommodation_requests` | Do you want to request any application or interview accommodations? | Required |
| `privacy.privacy_notice` | May the bot acknowledge standard employer privacy notices, or should each one pause for you? | Required |
| `privacy.talent_pool` | Should employers retain your application for future job opportunities? | Required |
| `privacy.future_contact` | Do you opt in to being contacted about future opportunities? | Required |
| `privacy.recruiter_contact_method` | How should recruiters contact you: email, phone, or another method? | Required |
| `privacy.sms` | Do you consent to employer text messages (SMS)? | Required |
| `privacy.marketing` | Do you consent to employer marketing messages? | Required |
| `privacy.signature_and_attestation` | How should typed signatures, certifications of truthfulness, and attestations be handled? | Required |
| `privacy.arbitration_and_agreements` | Should the bot stop before arbitration agreements or other binding employer terms? | Required |
| `privacy.tax_credit_questionnaire` | How should voluntary or tax-credit questionnaires be handled? | Required |
| `privacy.assessments` | May the bot proceed when a job requires an assessment, exam, paid test, or identity verification? | Required |
| `privacy.sensitive_identifiers` | Confirm that the bot must stop and hand over any request for a Social Security number, national ID, bank details, or birthdate. | Required |

## 11. Search and application preferences

Stored under `preferences` in `standard_answers.json`.

| Field | Question | Flag |
|---|---|---|
| `preferences.target_roles` | What job titles or career fields are you targeting? | Required |
| `preferences.target_companies` | Which specific companies should the career-board search monitor? Give an empty list if none. | Required |
| `preferences.excluded_companies` | Which companies or industries must the bot never apply to? | Required |
| `preferences.excluded_job_terms` | Which job types or title terms should always be excluded? | Required |
| `preferences.how_heard` | When asked how you heard about a job, should the bot name the actual source platform? | Required |
| `preferences.date_rule` | If a form needs exact dates and only a month or year is known, how should dates be filled? | Required |
| `preferences.resume_preferences` | What resume length, contact details to show, tone, and formatting do you prefer? | Required |
| `preferences.cover_letter_preferences` | What tone and content do you prefer in cover letters? | Required |
| `preferences.application_mode` | Should every application wait for your approval, or may qualifying jobs be submitted automatically? | Required |
| `preferences.daily_application_limit` | What is the maximum number of applications per day? | Required |
| `preferences.review_before_submit` | Should the bot show you each completed application before final submission? | Required |
| `preferences.account_creation` | May the bot create employer-site accounts using your vault-generated passwords, or must you create them? | Required |
| `preferences.employer_account_email` | Which email should be used for employer-site (ATS) accounts? | Required before creating an employer account |
| `preferences.application_email_same_as_alerts` | Will job-alert emails arrive in the same email account used for applications? | Required |
| `preferences.alert_source` | Should job alerts go to the bot's own email inbox (`bot_inbox`, default, no connector needed) or a connected Gmail (`gmail`)? | Required |
| `preferences.alert_email` | Which address receives the alerts (the bot's `+jobs` address, or the Gmail address)? | Required |
| `preferences.platforms` | Which job platforms should be enabled? | Required |
| `preferences.notifications` | When and how should the bot notify you about runs, blockers, and review leads? | Required |
| `preferences.schedule` | What time should the weekday scan run, and should new alert emails trigger processing? | Required |
| `preferences.data_retention` | How long should the bot keep your profile and application files? | Required |

## Search rules

Create one file per job category in `<root>/job_configs/`, starting from `job_config_template.json`.

| # | Question | Flag |
|---|---|---|
| S1 | What search keywords and equivalent job titles belong to each category? | Required |
| S2 | Which locations, radius, local towns, and remote regions apply to each category? | Required |
| S3 | Does each category use the global pay floor, or a different one? How should jobs with unlisted pay or ranges crossing the floor be handled? | Required |
| S4 | What auto-apply threshold should be used? The default is 7.0 out of 10. | Required |
| S5 | Which conditions need manual review or cause a skip: security clearance, licenses, medical exams, degrees, years of experience you lack, or other conditions? | Required |
| S6 | How many years in a skill you lack should trigger manual review? The default is 3. | Required |
| S7 | Which public company career boards should be monitored (Greenhouse, Ashby, Lever, SmartRecruiters, Workday)? | Required |
| S8 | Keep the default scoring weights or change them? | Required |

## Accounts and notifications

| # | Account or step | Flag |
|---|---|---|
| A1 | If `alert_source` is `bot_inbox`: turn on the bot's email address, record it under `accounts.bot_inbox`, and set up the user's auto-forward of Indeed/LinkedIn alerts to its `+jobs` tag. If `gmail`: connect the user's Gmail and verify it matches `preferences.alert_email`. | Required if email alerts are enabled |
| A2 | User signs in to Indeed in the bot's browser. Verify the signed-in account. | Required if Indeed is enabled |
| A3 | User signs in to LinkedIn in the bot's browser. Verify the signed-in account. | Required if LinkedIn is enabled |
| A4 | User signs in to Glassdoor or any other chosen job board. | Required if that platform is enabled |
| A5 | User creates daily Indeed alerts for each keyword and location combination, delivered to the connected mailbox. | Required if email alerts are enabled |
| A6 | User optionally creates LinkedIn job alerts to the same mailbox. | Optional |
| A7 | Choose the account email for employer ATS accounts (`preferences.employer_account_email`) and whether the user permits creating them with vault-generated passwords (`preferences.account_creation`). | Required |
| A8 | Sign in to individual employer ATS sites when a specific application needs one. | When needed |
| A9 | User approves the routine schedule and the email-trigger routine, or records that they only want manual runs. | Required |

## Final confirmation

1. Run `validate_setup.py` and resolve every missing item.
2. Show the user the completed profile, standard answers, and search rules.
3. Only after the user confirms, run `validate_setup.py --confirm`. The master profile is then the read-only source of truth.
4. Run a dry scan and show the results before the first application.

## Questions that appear later

Category-specific screening questions cannot all be predicted. If a form asks anything new, stop before submitting and ask the user. Save a reusable answer only if the user confirms it can be reused, under `additional_answers` as `{"question": "...", "answer": "...", "reusable": true}`. Job-specific essays, assessments, and legal agreements are asked per application. Store answers only for reuse when the meaning of the questions is the same.
