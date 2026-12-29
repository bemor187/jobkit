#!/usr/bin/env python3
"""Generate tools/setup_cards.json (question cards for setup). Standard library only."""
import json, sys
from pathlib import Path

def o(label, value):
    return {"label": label, "value": value}

def q(key, prompt, options=(), custom=False, multi=False, **extra):
    d = {"key": key, "prompt": prompt,
         "options": [o(l, key + "=" + v) for l, v in options],
         "allowCustom": bool(custom)}
    if multi:
        d["multiSelect"] = True
    d.update(extra)
    return d

YESNO = [("Yes", "yes"), ("No", "no")]
CONSENT = [("Yes", "yes"), ("No", "no"), ("Decline", "decline"), ("Ask me each time", "ask")]
PAY_ACTION = [("Skip the job", "skip"), ("Manual review", "manual_review"), ("Allow", "allow")]
TRIG_ACTION = [("Manual review", "manual_review"), ("Skip the job", "skip")]
NONE = [("None", "none")]

def yn(key, prompt, **kw):
    return q(key, prompt, YESNO, **kw)

def text(key, prompt, none=False, common=(), multi=False, **kw):
    opts = list(common) + (NONE if none else [])
    assert opts, key
    return q(key, prompt, opts, custom=True, multi=multi, **kw)

def chat(key, prompt, **kw):
    d = {"key": key, "prompt": prompt}
    d.update(kw)
    return d

cards = []
def card(id_, title, questions, **kw):
    c = {"id": id_, "title": title, "kind": "card", "questions": questions}
    c.update(kw)
    cards.append(c)

def chatcard(id_, title, questions, **kw):
    c = {"id": id_, "title": title, "kind": "chat", "questions": questions}
    c.update(kw)
    cards.append(c)

def more(id_, prefix, noun, **kw):
    key = prefix + ".add_another"
    card(id_, "Add another " + noun + "?", [q(key, "Add another " + noun + "?", [("Yes, add another", "yes"), ("No, that's all", "no")])],
         repeat=prefix, role="more", control=True, **kw)

# 1. Resume
card("resume_source", "Resume source", [
    q("resume.source", "Will you upload a resume, share your LinkedIn profile, or start from scratch?",
      [("Upload a resume", "existing_resume"), ("Share my LinkedIn profile", "linkedin_profile"), ("Start from scratch", "from_scratch")]),
])
chatcard("resume_contact", "Resume contact details and summary", [
    chat("resume.pasted_text", "Paste or attach your resume or LinkedIn profile text (optional).", optional=True,
         showIf={"key": "resume.source", "in": ["existing_resume", "linkedin_profile"]}),
    chat("resume.contact.name", "What name may appear on submitted documents?"),
    chat("resume.contact.location", "What city and region may appear on submitted documents?"),
    chat("resume.contact.phone", "What phone number may appear on submitted documents?"),
    chat("resume.contact.email", "What email may appear on submitted documents?"),
    chat("resume.summary", "What short professional summary describes you?"),
], note="If a resume was uploaded or emailed, prefill these from it and confirm each fact.")

card("resume_links_history", "Resume links and work history", [
    text("resume.contact.links", "Which public links may appear on submitted documents?", none=True),
    q("resume.no_work_history", "Do you have any work history to list (including self-employment)?",
      [("Yes, I have work history", "no"), ("No work history", "yes")]),
])
chatcard("resume_job", "Job {n}", [
    chat("resume.jobs[{i}].employer", "Exact employer"),
    chat("resume.jobs[{i}].title", "Exact title"),
    chat("resume.jobs[{i}].location", "Location"),
    chat("resume.jobs[{i}].employment_type", "Employment type"),
    chat("resume.jobs[{i}].start_date", "Start date (YYYY-MM or YYYY)"),
    chat("resume.jobs[{i}].end_date", "End date (YYYY-MM, YYYY, or Present)"),
    chat("resume.jobs[{i}].reason_for_leaving", "Reason for leaving"),
    chat("resume.jobs[{i}].may_contact", "May this employer or supervisor be contacted? (yes/no)"),
], repeat="resume.jobs", role="template", skipIf={"key": "resume.no_work_history", "in": ["yes"]},
   note="Include self-employment and concurrent roles.")
chatcard("resume_job_details", "Job {n}: duties and achievements", [
    chat("resume.jobs[{i}].responsibilities", "Responsibilities"),
    chat("resume.jobs[{i}].achievements", "Verified achievements"),
], repeat="resume.jobs", role="part", skipIf={"key": "resume.no_work_history", "in": ["yes"]})
more("resume_job_more", "resume.jobs", "job", skipIf={"key": "resume.no_work_history", "in": ["yes"]})

chatcard("resume_skills", "Skill group {n}", [
    chat("resume.skills[{i}].group", "Skill area"),
    chat("resume.skills[{i}].skills", "Skills in this area, with verified years and proficiency where known"),
], repeat="resume.skills", role="template")
more("resume_skills_more", "resume.skills", "skill group")

card("resume_education_none", "Education", [
    q("resume.no_education", "Do you have any schools or education to list?",
      [("Yes, I have education to list", "no"), ("No education to list", "yes")]),
])
chatcard("resume_school", "School {n}", [
    chat("resume.schools[{i}].institution", "School"),
    chat("resume.schools[{i}].credential", "Credential or coursework (say if no degree was earned)"),
    chat("resume.schools[{i}].field_of_study", "Field of study"),
    chat("resume.schools[{i}].location", "Location"),
    chat("resume.schools[{i}].dates", "Start and end dates"),
    chat("resume.schools[{i}].status", "Completion status"),
], repeat="resume.schools", role="template", skipIf={"key": "resume.no_education", "in": ["yes"]})
more("resume_school_more", "resume.schools", "school", skipIf={"key": "resume.no_education", "in": ["yes"]})

card("resume_certifications_none", "Certifications", [
    q("resume.no_certifications", "Do you have any certifications, licenses, or training to list?",
      [("Yes, I have some to list", "no"), ("None to list", "yes")]),
])
chatcard("resume_certification", "Certification {n}", [
    chat("resume.certifications[{i}].name", "Name"),
    chat("resume.certifications[{i}].issuer", "Issuer"),
    chat("resume.certifications[{i}].issue_date", "Issue date"),
    chat("resume.certifications[{i}].expiration", "Expiration (or \"does not expire\")"),
    chat("resume.certifications[{i}].status", "Status (optional)"),
], repeat="resume.certifications", role="template", skipIf={"key": "resume.no_certifications", "in": ["yes"]})
more("resume_certification_more", "resume.certifications", "certification", skipIf={"key": "resume.no_certifications", "in": ["yes"]})

card("resume_extras", "Extras and private facts", [
    text("resume.extras.projects", "Projects that may be used?", none=True),
    text("resume.extras.volunteer_military_training", "Volunteer work, military service, or training?", none=True),
    text("resume.extras.publications_awards", "Publications, awards, or credits?", none=True),
    text("resume.extras.languages", "Languages and proficiency?", none=True),
    text("resume.private_information", "Confidential facts that must never appear in documents?", none=True),
    text("resume.tailoring_preferences", "Tailoring preferences? (optional)", none=True),
])

# 2. Identity
chatcard("identity_name", "Legal name", [
    chat("identity.legal_first_name", "What is your legal first name?"),
    chat("identity.legal_last_name", "What is your legal last name?"),
    chat("identity.preferred_name", "What preferred name should appear on resumes and forms?"),
])
chatcard("identity_contact", "Contact details and address", [
    chat("identity.email", "Which email should employers use to contact you?"),
    chat("identity.phone", "What phone number should go on applications, including country code?"),
    chat("identity.address_line1", "What is your street address?"),
    chat("identity.address_line2", "Apartment, unit, or second address line? (\"none\" if none)"),
    chat("identity.city", "What city do you live in?"),
    chat("identity.state", "What state, province, or region do you live in?"),
    chat("identity.postal_code", "What is your postal or ZIP code?"),
    chat("identity.country", "What country do you live in?"),
])
card("identity_other", "Phone type, time zone, names, links, and other details", [
    q("identity.phone_type", "Is your phone mobile, home, or work?", [("Mobile", "mobile"), ("Home", "home"), ("Work", "work")], custom=True),
    text("identity.timezone", "What is your time zone? (IANA name)", common=[
        ("Eastern (America/New_York)", "America/New_York"), ("Central (America/Chicago)", "America/Chicago"),
        ("Mountain (America/Denver)", "America/Denver"), ("Pacific (America/Los_Angeles)", "America/Los_Angeles"),
        ("UK (Europe/London)", "Europe/London"), ("UTC", "UTC")]),
    text("identity.previous_addresses", "Previous addresses to provide if a form asks? (optional)", none=True),
    text("identity.links", "Which public links may be shared (LinkedIn, GitHub, portfolio, website)? Type URLs labeled by site.", none=True),
    text("identity.near_major_airport", "Do you live near a major airport? Which one? (optional)", none=True),
    text("identity.legal_middle_name", "What is your legal middle name?", none=True),
    text("identity.suffix", "Do you use a name suffix, such as Jr. or III? (optional)", none=True),
    text("identity.previous_names", "Any previous or alternate names? (optional)", none=True),
])

# 3. Eligibility
card("eligibility_basics", "Work eligibility", [
    yn("eligibility.minimum_age_eligible", "Are you at least 18, or otherwise old enough for the jobs sought?"),
    yn("eligibility.requires_sponsorship_now", "Do you need employer sponsorship now?"),
    yn("eligibility.requires_sponsorship_future", "Will you need sponsorship in the future?"),
    yn("eligibility.e_verify_consent", "May you authorize employment eligibility verification such as E-Verify?"),
    yn("eligibility.willing_to_obtain_clearance", "Are you willing to undergo a clearance or security investigation?"),
    text("eligibility.clearance", "What security clearance do you currently hold?", none=True),
    text("eligibility.government_employment", "Have you worked for a government, held public office, or served in the military?", none=True),
])
chatcard("eligibility_details", "Citizenship and authorization", [
    chat("eligibility.citizenship", "What is your citizenship or nationality for employment forms?"),
    chat("eligibility.authorized_countries", "In which countries are you legally authorized to work?"),
    chat("eligibility.work_authorization_details", "What type of work authorization do you have, and does it restrict employers or expire? (No document numbers)"),
    chat("eligibility.export_control_status", "What is your export-control status, such as being a U.S. person under ITAR/EAR?"),
])

# 4. Compensation
chatcard("compensation_amounts", "Pay", [
    chat("compensation.desired_annual", "What annual pay do you want entered on applications?"),
    chat("compensation.desired_hourly", "What hourly pay do you want entered for hourly or contract work?"),
    chat("compensation.floor_annual", "What is your absolute minimum annual pay?"),
    chat("compensation.floor_hourly", "What is your absolute minimum hourly pay?"),
])
card("compensation_rules", "Pay currency and rules", [
    text("compensation.currency", "Which currency should be used for pay?", common=[
        ("US dollar (USD)", "USD"), ("Canadian dollar (CAD)", "CAD"), ("Euro (EUR)", "EUR"),
        ("British pound (GBP)", "GBP"), ("Australian dollar (AUD)", "AUD")]),
    text("compensation.hours_per_year", "How many paid hours per year convert hourly to annual pay?", common=[
        ("2080 (40 h x 52, default)", "2080"), ("1950 (37.5 h x 52)", "1950"), ("1820 (35 h x 52)", "1820")]),
    text("compensation.form_pay_rule", "On forms, what pay should be entered?", common=[("Desired pay", "desired pay"), ("Pay floor", "floor pay")]),
    text("compensation.current_pay_disclosure", "If asked for current or previous pay, what should be answered?", common=[("Decline", "decline")]),
    q("compensation.acceptable_pay_types", "Which pay types do you accept?", [("Salary", "salary"), ("Hourly", "hourly"), ("Contract", "contract"), ("Commission", "commission"), ("Equity", "equity")], custom=True, multi=True),
    text("compensation.minimum_benefits", "Benefits or conditions you require?", none=True),
])

# 5. Location
chatcard("location_base", "Location", [
    chat("location.home_base", "What city and region is the center of your job search?"),
    chat("location.local_areas", "Which cities and towns fall within your commuting radius?"),
    chat("location.remote_regions", "From which country or regions must remote jobs allow you to work?"),
])
card("location_arrangements", "Commute, work arrangements, and travel", [
    text("location.local_radius_miles", "How far can you commute, in miles?", common=[
        ("Remote only (0 miles)", "0"), ("10 miles", "10"), ("25 miles", "25"), ("50 miles", "50")]),
    text("location.max_commute_minutes", "What is your maximum one-way commute?", common=[
        ("15 minutes", "15"), ("30 minutes", "30"), ("45 minutes", "45"), ("60 minutes", "60"), ("90 minutes", "90")]),
    yn("location.accept_remote", "Do you accept fully remote jobs?"),
    yn("location.accept_hybrid", "Do you accept hybrid jobs within your radius?"),
    yn("location.accept_onsite", "Do you accept onsite jobs within your radius?"),
    yn("location.willing_to_relocate", "Are you willing to relocate?"),
])
card("location_transport", "Travel, relocation, and transportation", [
    yn("location.overnight_travel", "Do you accept overnight or international travel?"),
    yn("location.passport", "Do you have a valid passport?"),
    text("location.max_travel_percent", "Maximum percentage of work travel you accept?", common=[("0%", "0"), ("10%", "10"), ("25%", "25"), ("50%", "50")]),
    text("location.relocation_locations", "If willing to relocate, where, and is assistance required?", none=True),
    text("location.drivers_license", "Do you have a valid driver's license? (class and region if yes, no number)", common=[("No", "no")]),
    text("location.reliable_transportation", "Do you have reliable transportation, and can you drive for work or rent a car?", common=[("Yes", "yes"), ("No", "no")]),
    text("location.travel_documents", "Other travel ID, such as REAL ID? (optional, no numbers)", none=True),
])

# 6. Availability
card("availability_start", "Start and schedule", [
    text("availability.start_notice", "How much notice do you need before starting?", common=[("Immediately", "immediately"), ("1 week", "1 week"), ("2 weeks", "2 weeks"), ("1 month", "1 month")]),
    text("availability.earliest_start_date", "Specific earliest start date, or based on notice?", common=[("Based on notice", "based on notice")]),
    q("availability.employment_types", "Which employment types do you accept?", [("Full-time", "full-time"), ("Part-time", "part-time"), ("Contract", "contract"), ("Temporary", "temporary"), ("Internship", "internship"), ("Freelance", "freelance")], custom=True, multi=True),
    text("availability.available_days_hours", "Which days and hours can you work?", common=[("Weekdays, daytime", "weekdays, daytime"), ("Any day or hour", "any day or hour")]),
    q("availability.shifts", "Which shifts can you work?", [("Day", "day"), ("Evening", "evening"), ("Night", "night"), ("Rotating", "rotating"), ("Split", "split")], custom=True, multi=True),
])
card("availability_conditions", "Schedule conditions", [
    yn("availability.weekends", "Can you work weekends?"),
    yn("availability.holidays", "Can you work holidays?"),
    yn("availability.overtime", "Can you work overtime or extended shifts?"),
    yn("availability.on_call", "Can you work on-call schedules?"),
    text("availability.planned_time_off", "Planned time off soon after a possible start?", none=True),
    text("availability.interview_availability", "When are you generally available for interviews? (optional)", common=[("Weekdays, business hours", "weekdays, business hours")]),
])
card("availability_physical", "Work environment and physical duties", [
    q("availability.work_environment", "Which work environments do you accept?", [("Office", "office"), ("Home", "home"), ("Shop", "shop"), ("Outdoors", "outdoors"), ("Field", "field"), ("Heights", "heights")], custom=True, multi=True),
    text("availability.max_lift", "Maximum weight you can safely lift, with units?", none=True),
    text("availability.physical_capabilities", "Can you stand, walk, climb, wear protective equipment, and do other physical duties?", common=[("No limits", "no limits")]),
    yn("availability.essential_functions", "Can you perform the essential functions of your target jobs, with or without accommodation?"),
    text("availability.remote_setup", "Do you have the equipment, internet, and workspace for remote work?", common=[("Yes", "yes"), ("No", "no")]),
    text("availability.own_tools", "Do you have your own tools or equipment for work? (optional)", none=True),
])

# 7. History
card("history_status", "Employment status and references", [
    text("history.currently_employed", "Are you currently employed?", common=[("Yes", "yes"), ("No", "no")]),
    yn("history.contact_current_employer", "May prospective employers contact your current employer?"),
    text("history.contact_previous_employers", "May employers contact previous employers or supervisors?", common=[("Yes", "yes"), ("No", "no")]),
    text("history.references", "What references may be shared, with their permission?", common=[("Available upon request", "available upon request")], none=True),
    text("history.union", "Union membership, requirements, or preferences? (optional)", none=True),
])
card("history_details", "Employment history details", [
    text("history.previously_applied_or_worked", "Which employers have you worked for or applied to outside this assistant? Note any that should not be contacted.", none=True),
    text("history.discharged_or_forced_to_resign", "Have you ever been discharged, terminated, or forced to resign? If yes, type the exact answer to use.", common=[("No", "no")]),
    text("history.disciplinary_history", "Any disciplinary history to disclose if asked?", none=True),
    text("history.employment_gaps", "Any employment gaps, and how should they be explained?", none=True),
    text("history.non_compete", "Are you bound by a non-compete, non-solicit, or other restriction?", none=True),
    text("history.outside_business", "Do you run an outside business or hold another job that could conflict?", none=True),
    text("history.relatives_or_referrals", "Relatives or connections at employers, or anyone referring you?", none=True),
    text("history.leadership", "Supervisory, management, hiring, or coaching experience?", none=True),
])

# 8. Education
card("education_level", "Education and credentials", [
    text("education.highest_education", "What is your highest completed level of education?", common=[
        ("High school", "high school"), ("Some college", "some college"), ("Associate degree", "associate degree"),
        ("Bachelor's degree", "bachelor's degree"), ("Master's degree", "master's degree"), ("Doctorate", "doctorate")]),
    text("education.degrees", "Which degrees have you completed?", none=True),
    text("education.gpa", "Do you want to disclose a GPA? (optional)", common=[("Decline", "decline")]),
    text("education.licenses_certifications", "Which licenses and certifications do you hold, with issuer and expiration?", none=True),
    text("education.willing_to_obtain_credentials", "Which additional credentials are you willing to obtain?", none=True),
    text("education.languages", "Which languages do you speak, read, and write, and at what proficiency?", common=[("English (native)", "English (native)")]),
])
chatcard("education_skill_years", "Years per skill", [
    chat("education.skill_years", "For each important skill, how many years can you truthfully state? (one per line as skill: years)"),
])
card("education_claims", "Experience and claims", [
    text("education.total_years_experience", "How many total years of professional experience may be stated?", common=[
        ("Less than 1 year", "less than 1"), ("1 year", "1"), ("2 years", "2"), ("3 years", "3"), ("5 years", "5"), ("10 or more years", "10+")]),
    text("education.never_claim", "Which skills, licenses, degrees, or claims must never be made about you?", none=True),
    text("education.needs_confirmation", "Which facts are uncertain and must not be claimed until you confirm them?", none=True),
])

# 9. Disclosures
card("disclosures_checks", "Background checks", [
    q("disclosures.background_check", "Consent to a pre-employment background check?", CONSENT),
    q("disclosures.government_background_check", "Consent to a government background check?", CONSENT),
    q("disclosures.credit_check", "Consent to an employment credit check?", CONSENT),
    q("disclosures.drug_test", "Willing to take a pre-employment drug test?", CONSENT),
    q("disclosures.medical_exam", "Willing to take a job-required medical exam?", CONSENT),
    q("disclosures.driving_record_check", "Consent to a driving-record check?", CONSENT),
])
card("disclosures_other", "Convictions and conflicts", [
    text("disclosures.conviction_disclosure", "If asked about criminal convictions, what truthful answer should be given?", common=[("Ask me each time", "ask each time")]),
    text("disclosures.conviction_details", "Exact wording to accompany that answer?", none=True),
    text("disclosures.conflict_of_interest", "Any other conflicts of interest an employer should know?", none=True),
])

# 10. Privacy
card("privacy_voluntary", "Voluntary disclosures", [
    q("privacy.eeo", "For voluntary demographic questions, decline all or give specific answers?", [("Decline all", "decline"), ("Specific answers (I'll type them)", "specific")], custom=True),
    q("privacy.ai_processing_consent", "Consent to employers using AI to evaluate your application?", CONSENT),
    text("privacy.accommodation_requests", "Any application or interview accommodations to request?", none=True),
    q("privacy.privacy_notice", "Acknowledge standard privacy notices, or pause for each?", [("Acknowledge standard notices", "yes"), ("Pause and ask me", "ask"), ("Decline", "decline")]),
    yn("privacy.talent_pool", "Should employers keep your application for future jobs?"),
    yn("privacy.future_contact", "Opt in to contact about future opportunities?"),
])
card("privacy_contact", "Contact consent and agreements", [
    text("privacy.recruiter_contact_method", "How should recruiters contact you?", common=[("Email", "email"), ("Phone", "phone"), ("Email or phone", "email or phone")]),
    yn("privacy.sms", "Consent to employer text messages (SMS)?"),
    yn("privacy.marketing", "Consent to employer marketing messages?"),
    text("privacy.signature_and_attestation", "How should typed signatures and attestations be handled?", common=[("Ask me before signing", "ask me before signing")]),
    text("privacy.arbitration_and_agreements", "Stop before arbitration or other binding terms?", common=[("Yes, stop and ask me", "stop and ask me")]),
    text("privacy.tax_credit_questionnaire", "How should voluntary or tax-credit questionnaires be handled?", common=[("Decline", "decline"), ("Ask me each time", "ask each time")]),
    text("privacy.assessments", "Proceed when a job requires an assessment, test, or ID verification?", common=[("Ask me first", "ask me first")]),
    yn("privacy.sensitive_identifiers", "Confirm: always stop and hand over requests for ID numbers, bank details, or birthdates?"),
])

# 11. Preferences
chatcard("preferences_targets", "Target roles", [
    chat("preferences.target_roles", "What job titles or career fields are you targeting?"),
])
card("preferences_documents", "Target companies, exclusions, and application documents", [
    text("preferences.target_companies", "Which specific companies should the career-board search monitor?", none=True),
    text("preferences.excluded_companies", "Which companies or industries must never be applied to?", none=True),
    text("preferences.excluded_job_terms", "Which job types or title terms should always be excluded?", none=True),
    text("preferences.how_heard", "When asked how you heard about a job, name the actual source?", common=[("Yes, name the source", "name the actual source platform")]),
    text("preferences.date_rule", "If exact dates are needed but only a month or year is known, how to fill them?", common=[("Use the first day of the month", "use the first day of the month"), ("Ask me", "ask me")]),
    text("preferences.resume_preferences", "Resume length, contact details, tone, and formatting?", common=[("One page, standard format", "one page, standard format")]),
    text("preferences.cover_letter_preferences", "Cover letter tone and content?", common=[("Short and professional", "short and professional")]),
])
card("preferences_approval", "Application approval", [
    q("preferences.application_mode", "Should every application wait for your approval?", [("Ask before every submission", "review_each"), ("Auto-submit jobs meeting every rule", "auto_apply")]),
    text("preferences.daily_application_limit", "Maximum applications per day?", common=[("5", "5"), ("10", "10"), ("20", "20")]),
    yn("preferences.review_before_submit", "Show each completed application before final submission?"),
    text("preferences.notifications", "When and how should you be notified about runs, blockers, and leads?", common=[("After each run, in chat", "after each run, in chat")]),
    text("preferences.data_retention", "How long should your profile and application files be kept?", common=[("Until I ask to delete them", "until I ask to delete them")]),
])

# 12. Search rules
chatcard("search_category_basics", "Job category {n}: keywords and locations", [
    chat("search.categories[{i}].category", "Category name"),
    chat("search.categories[{i}].keywords", "Search keywords and equivalent job titles"),
    chat("search.categories[{i}].locations", "Local search locations"),
    chat("search.categories[{i}].radius_miles", "Search radius in miles (blank = use your commute radius)"),
    chat("search.categories[{i}].local_areas", "Towns within the radius (blank = use your location answer)"),
    chat("search.categories[{i}].remote.allowed_regions", "Remote regions allowed (blank = use your location answer)"),
], repeat="search.categories", role="template")
card("search_category_rules", "Job category {n}: rules", [
    yn("search.categories[{i}].local_enabled", "Search local jobs for this category?"),
    yn("search.categories[{i}].onsite_enabled", "Include onsite jobs?"),
    yn("search.categories[{i}].hybrid_enabled", "Include hybrid jobs?"),
    yn("search.categories[{i}].remote.enabled", "Search remote jobs?"),
    q("search.categories[{i}].below_floor_action", "Jobs paying below the floor?", PAY_ACTION),
    q("search.categories[{i}].crossing_floor_action", "Pay ranges that cross the floor?", PAY_ACTION),
    q("search.categories[{i}].unlisted_pay_action", "Jobs with no listed pay?", PAY_ACTION),
    text("search.categories[{i}].min_auto_apply_score", "Auto-apply score threshold (0 to 10)?", common=[
        ("6", "6"), ("7 (default)", "7"), ("8", "8"), ("9", "9"), ("10", "10")]),
], repeat="search.categories", role="part")
card("search_category_flags", "Job category {n}: review flags", [
    q("search.categories[{i}].manual_review_triggers.clearance.action", "Jobs requiring security clearance?", TRIG_ACTION),
    q("search.categories[{i}].manual_review_triggers.license.action", "Jobs requiring licenses?", TRIG_ACTION),
    q("search.categories[{i}].manual_review_triggers.medical.action", "Jobs requiring medical exams?", TRIG_ACTION),
    yn("search.categories[{i}].degree_rule.enabled", "Flag required degrees you don't hold?"),
    text("search.categories[{i}].manual_review_triggers.custom.terms", "Other conditions to flag?", none=True),
    text("search.categories[{i}].experience_rule.years", "Years in a missing skill that trigger review?", common=[
        ("1 year", "1"), ("2 years", "2"), ("3 years (default)", "3"), ("5 years", "5")]),
    q("search.categories[{i}].experience_rule.action", "Missing experience: action?", TRIG_ACTION),
    q("search.categories[{i}].scoring_weights_choice", "Scoring weights?", [("Keep defaults", "default"), ("Change them (I'll type weights)", "custom")], custom=True),
], repeat="search.categories", role="part")
card("search_category_extra", "Job category {n}: optional filters", [
    text("search.categories[{i}].category_keywords", "Extra equivalent title terms for matching (optional)", none=True),
    text("search.categories[{i}].exclude_keywords", "Title words that exclude a job (optional)", none=True),
    text("search.categories[{i}].excluded_companies", "Companies to skip for this category (optional)", none=True),
    text("search.categories[{i}].dealbreakers", "Dealbreaker phrases that skip a job (optional)", none=True),
    text("search.categories[{i}].pay_floor.annual", "Different annual pay floor for this category? (optional)", common=[("Same as my overall floor", "same")]),
    text("search.categories[{i}].pay_floor.hourly", "Different hourly pay floor for this category? (optional)", common=[("Same as my overall floor", "same")]),
    q("search.categories[{i}].employment_types", "Employment types for this category (optional)", [("Full-time", "full-time"), ("Part-time", "part-time"), ("Contract", "contract"), ("Temporary", "temporary"), ("Internship", "internship"), ("Freelance", "freelance")], custom=True, multi=True),
    q("search.categories[{i}].platforms", "Platforms for this category (optional)", [("Indeed", "indeed"), ("LinkedIn", "linkedin"), ("Glassdoor", "glassdoor"), ("Company career boards", "ats"), ("Email job alerts", "email_alerts")], custom=True, multi=True),
], repeat="search.categories", role="part", optional=True)
more("search_category_more", "search.categories", "job category")
card("search_boards", "Company career boards", [
    text("search.boards.greenhouse", "Greenhouse boards to monitor (optional; type names separated by commas)", none=True),
    text("search.boards.lever", "Lever boards (optional; type names separated by commas)", none=True),
    text("search.boards.ashby", "Ashby boards (optional; type names separated by commas)", none=True),
    text("search.boards.smartrecruiters", "SmartRecruiters boards (optional; type names separated by commas)", none=True),
    text("search.boards.workday", "Workday boards, each as host, tenant, site (optional)", none=True),
    q("search.boards_reviewed", "Have you decided which company boards to monitor?", [("Yes, use the boards I listed", "yes"), ("No company boards for now", "none")]),
])

# 13. Accounts
card("accounts_platforms", "Platforms and alerts", [
    q("preferences.platforms", "Which job platforms should be enabled?", [("Indeed", "indeed"), ("LinkedIn", "linkedin"), ("Glassdoor", "glassdoor"), ("Company career boards", "ats"), ("Email job alerts", "email_alerts")], multi=True),
    q("preferences.alert_source", "Where should job alerts arrive?", [("Assistant's own inbox (default)", "bot_inbox"), ("A connected Gmail", "gmail"), ("No email alerts", "none")]),
    yn("preferences.application_email_same_as_alerts", "Will alerts arrive in the email used for applications?"),
])
chatcard("accounts_alert_email", "Alert email", [
    chat("preferences.alert_email", "Which address receives the alerts (the assistant's +jobs address, or your Gmail)? If not using alerts, give your application email."),
])
card("accounts_employer", "Employer accounts and schedule", [
    q("preferences.account_creation", "May employer-site accounts be created with vault-generated passwords?", [("Yes, allowed", "allowed"), ("Ask me each time", "ask"), ("No, I'll create them", "user")]),
    q("accounts.routines_decision", "Scheduled runs or manual runs only?", [("Run on a schedule", "scheduled"), ("Manual runs only", "manual runs only")]),
    text("preferences.schedule", "Weekday scan time, and should new alert emails start processing?", common=[("Weekdays 9 AM, alerts on arrival", "weekdays 9 AM, process new alert emails"), ("Manual runs only", "manual runs only")]),
])
chatcard("accounts_employer_email", "Employer-account email", [
    chat("preferences.employer_account_email", "Which email should be used for employer-site accounts?"),
])

out = {
    "version": 1,
    "note": "Question cards for setup. kind=card is sent with SendQuestion; kind=chat is asked in chat. {i} is the zero-based index and {n} the one-based number of a repeatable entry. Control questions (add_another) are kept in inbox/setup_cards_state.json only.",
    "cards": cards,
    "chat_only_fields": sorted({qq["key"] for c in cards if c["kind"] == "chat" for qq in c["questions"]}),
}
for c in cards:
    assert 1 <= len(c["questions"]) <= 8, c["id"]
    if c["kind"] == "card":
        for qq in c["questions"]:
            assert 1 <= len(qq["options"]) <= 6, (c["id"], qq["key"])
            for op in qq["options"]:
                assert op["value"].startswith(qq["key"] + "="), op
ids = [c["id"] for c in cards]
assert len(ids) == len(set(ids))
if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
    print("Usage: build_setup_cards.py [output.json]\nRegenerates setup_cards.json beside this script, or writes to output.json.")
    sys.exit(0)
if len(sys.argv) > 2 or (len(sys.argv) > 1 and sys.argv[1].startswith("-")):
    sys.exit("Usage: build_setup_cards.py [output.json]")
path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "setup_cards.json"
path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(cards), "cards;", sum(c["kind"] == "chat" for c in cards), "chat-only cards;", len(out["chat_only_fields"]), "chat-only field templates")
