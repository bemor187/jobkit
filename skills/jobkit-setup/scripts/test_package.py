#!/usr/bin/env python3

import re, argparse, csv, json, os, subprocess, sys, tempfile, shutil
from pathlib import Path
from email.message import EmailMessage

ap=argparse.ArgumentParser(description="Offline integration test for the portable job-search package.")
ap.add_argument("--package",default=str(Path(__file__).resolve().parents[2]))
a=ap.parse_args()
P=Path(a.package).resolve()
temp=Path(tempfile.mkdtemp(prefix="jobbot-test-"))
root=temp/"workspace"
count=0

def check(cond,msg):
 global count
 if not cond:raise AssertionError(msg)
 count+=1

def run(script,*args,ok=True):
 path=Path(script)
 if not path.is_absolute():path=root/"tools"/script
 cmd=(["bash",str(path)] if path.suffix==".sh" else [sys.executable,str(path)])+[str(x) for x in args]
 env=dict(os.environ);env.pop("JOBBOT_ROOT",None)
 r=subprocess.run(cmd,capture_output=True,text=True,env=env,cwd=str(temp))
 if ok and r.returncode!=0:
  raise AssertionError("Command failed: "+" ".join(cmd)+"\n"+r.stdout+"\n"+r.stderr)
 return r

def save(name,data):
 p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(data,indent=2));return p
def load(name):return json.loads((root/name).read_text())

def populate(root):


    from pathlib import Path

    def load(n):return json.loads((root/n).read_text())
    def save(n,d):(root/n).write_text(json.dumps(d,indent=2))

    schema=load("tools/answer_schema.json")
    ans=load("standard_answers.json")
    for path,s in schema.items():
     g,f=path.split(".")
     if not s["required"]:continue
     t=s["type"]
     v={"text":"none","list":[],"dict":{},"number":0,"yesno":"no","consent":"decline",
        "mode":"review_each","list_or_text":[],"text_or_dict":"decline"}[t]
     ans[g][f]=v

    ans["identity"].update(legal_first_name="Alex",legal_middle_name="none",legal_last_name="Example",
     preferred_name="Alex Example",email="alex@example.com",phone="555-0100",city="Springfield",
     state="Example State",postal_code="00000",country="Example Country",timezone="UTC",address_line1="1 Test Street")
    ans["compensation"].update(currency="USD",desired_annual=100000,desired_hourly=50,floor_annual=60000,floor_hourly=30,hours_per_year=2000,form_pay_rule="desired")
    ans["location"].update(home_base="Springfield",local_radius_miles=25,local_areas=["Springfield","Shelbyville"],
     accept_remote="yes",remote_regions=["United States"],accept_hybrid="yes",accept_onsite="yes")
    ans["education"].update(never_claim=["RestrictedCredential"],needs_confirmation=["UnconfirmedSkill"],
     skill_years={"inventory":4,"purchasing":3},highest_education="none")
    ans["preferences"].update(platforms=["indeed","linkedin","ats","email_alerts"],alert_source="bot_inbox",alert_email="alex+jobs@example.com",
     target_roles=["Inventory Coordinator"],application_mode="review_each",daily_application_limit=5)
    save("standard_answers.json",ans)

    p=root/"master_resume.md"
    t=p.read_text()
    t=re.sub(r"\{\{TODO.*?\}\}","Synthetic test value",t)
    t+="\nSynthetic verified skills: Inventory Coordinator; inventory; purchasing.\n"
    p.write_text(t + chr(10) + 'RestrictedCredential' + chr(10))

    c=load("job_configs/general.json")
    c.update(keywords=["inventory coordinator"],category_keywords=["inventory specialist"],exclude_keywords=["intern"],
     locations=["Springfield"],radius_miles=25,local_enabled=True,local_areas=["Springfield","Shelbyville"],
     onsite_enabled=True,hybrid_enabled=True,
     remote={"enabled":True,"allowed_regions":["United States","USA"],"accept_exact_locations":[]},
     pay_floor={"annual":60000,"hourly":30,"currency":"USD"},hours_per_year=2000,
     platforms=["indeed","linkedin","ats","email_alerts"])
    c["degree_rule"]={"enabled":True,"action":"manual_review"}
    c["manual_review_triggers"]["license"]["terms"]=["RestrictedCredential"]
    save("job_configs/general.json",c)

    o=load("onboarding.json")
    for k in o["accounts"]:
     o["accounts"][k]={"status":"disabled","verified_account":None} if k=="glassdoor" else {"status":"connected","verified_account":"alex@example.com"}
    o.update(email_alerts_created=True,routines_decision="manual runs only",boards_reviewed=True)
    save("onboarding.json",o)

try:
 init=P/"jobkit-setup/scripts/init_workspace.sh"
 run(init,root)
 check(run("validate_setup.py",ok=False).returncode==1,"blank setup must fail validation")
 check(run("linkedin_scan.py","--out",root/"runs/a","--fixture",root/"none",ok=False).returncode==4,"scan must be gated")
 populate(root)
 check(run("validate_setup.py","--before-confirmation").returncode==0,"fixture data valid")
 run("validate_setup.py","--confirm")
 run(init,root)
 check(load("onboarding.json")["profile_confirmed"],"reinitialization preserves user data")
 check(run("validate_setup.py").returncode==0,"confirmed setup ready")

 for p in sorted((root/"tools").glob("*.py")):
  if p.name in ("common.py","rules.py"):continue
  run(p,"--help")

 # Source backoff.
 run("source_blocks.py","record","indeed","blocked")
 run("source_blocks.py","record","indeed","blocked")
 check(run("source_blocks.py","status","indeed").returncode==0,"two blocks do not pause")
 run("source_blocks.py","record","indeed","blocked")
 check(run("source_blocks.py","status","indeed",ok=False).returncode==3,"three blocks pause")
 run("source_blocks.py","record","indeed","success")
 check(run("source_blocks.py","status","indeed").returncode==0,"success resets pause")

 assets=P/"jobkit-email-alerts/assets"
 run("indeed_scan.py","queries","--out",root/"runs/q.json")
 check(len(load("runs/q.json"))==3,"Indeed queries generated")
 captured=save("runs/captured.json",[
  {"title":"Inventory Coordinator","company":"Captured Example","location":"Springfield","url":"https://ca.indeed.com/viewjob?jk=abcdefabcdefabcd&x=1"},
  {"title":"Invalid","company":"Invalid","location":"Springfield","url":"https://www.indeed.com/viewjob?jk=bad"}])
 run("indeed_scan.py","collect","--cards",captured,"--out",root/"runs/indeed.json")
 check(len(load("runs/indeed.json"))==1,"Indeed collection filters invalid IDs")

 run("parse_alerts.py",assets,"--out",root/"runs/alerts.json")
 alerts=load("runs/alerts.json")
 by={c["id"]:c for c in alerts}
 check(len(alerts)==6,"email extraction and cross-email deduplication")
 c=by["indeed:1111111111111111"]
 check((c["title"],c["company"],c["location"],c["salary"],c["url"])==
       ("Inventory Coordinator","Example Warehouse","Springfield","$80,000 - $95,000 a year","https://www.indeed.com/viewjob?jk=1111111111111111"),"Indeed HTML fields")
 c=by["indeed:2222222222222222"]
 check(c["company"]=="Sample Supply" and c["location"]=="Remote, United States" and c["salary"]=="$40 - $45 an hour","wrapped Indeed link")
 c=by["indeed:4444444444444444"]
 check((c["title"],c["company"],c["location"])==("Stock Planner","Example Logistics","Shelbyville"),"plain text fields")
 check(by["linkedin:100000001"]["company"]=="Example Remote Company","LinkedIn email fields")
 check(len(load("runs/alerts.report.json")["unresolved_links"])==1,"opaque tracking link reported")

 msg=EmailMessage()
 msg["From"]="alerts@example.com";msg["To"]="alex@example.com";msg["Subject"]="SYNTHETIC TEST EMAIL"
 msg["Message-ID"]="<synthetic-1@example.com>"
 msg.set_content((assets/"synthetic_indeed_alert.txt").read_text())
 msg.add_alternative((assets/"synthetic_indeed_alert.html").read_text(),subtype="html")
 eml=root/"inbox/synthetic.eml";eml.write_bytes(msg.as_bytes())
 run("parse_alerts.py",eml,"--out",root/"runs/eml.json")
 check(len(load("runs/eml.json"))==4,"multipart EML parsing")
 run("parse_alerts.py","--mark-processed",root/"runs/eml.report.json")
 run("parse_alerts.py",eml,"--out",root/"runs/eml2.json")
 check(load("runs/eml2.json")==[],"processed email skipped")

 li_html="""<ul><li><div data-entity-urn="urn:li:jobPosting:200000001">
 <h3 class="base-search-card__title">Inventory Coordinator</h3>
 <h4 class="base-search-card__subtitle"><a>Linked Example</a></h4>
 <span class="job-search-card__location">Shelbyville</span>
 <span class="job-search-card__salary-info">$90,000 a year</span></div></li></ul>"""
 lif=save("runs/li_fixture.json",{"pages":[li_html,""]})
 run("linkedin_scan.py","--out",root/"runs/li","--fixture",lif)
 li=load("runs/li/new.json")
 check(len(li)==1 and li[0]["company"]=="Linked Example","LinkedIn guest search")
 det=root/"runs/det";det.mkdir()
 (det/"200000001.html").write_text('<div class="show-more-less-html__markup"><p>Manage inventory and purchasing.</p><p>Work with suppliers.</p></div>')
 run("linkedin_details.py","--cards",root/"runs/li/new.json","--out",root/"runs/li/detailed.json","--fixture-dir",det)
 li=load("runs/li/detailed.json")
 check("Manage inventory" in li[0].get("description",""),"LinkedIn details")

 boards=load("boards.json")
 boards["live"].update(greenhouse=["example"],lever=["example"],ashby=["example"],smartrecruiters=["example"],
                       workday=[["example.wd1.myworkdayjobs.com","example","External"]])
 save("boards.json",boards)
 af={
 "https://boards-api.greenhouse.io/v1/boards/example/jobs?content=true":{"jobs":[{"title":"Inventory Coordinator","location":{"name":"Springfield"},"absolute_url":"https://example.com/jobs/1","content":"<p>Manage inventory.</p>"}]},
 "https://api.lever.co/v0/postings/example?mode=json":[{"text":"Inventory Specialist","categories":{"location":"Springfield"},"hostedUrl":"https://example.com/jobs/2","descriptionPlain":"Manage inventory."}],
 "https://api.ashbyhq.com/posting-api/job-board/example?includeCompensation=true":{"jobs":[{"title":"Inventory Coordinator","location":"United States","isRemote":True,"jobUrl":"https://example.com/jobs/3"}]},
 "https://api.smartrecruiters.com/v1/companies/example/postings?limit=100&offset=0":{"content":[{"id":"4","name":"Inventory Coordinator","location":{"city":"Springfield"},"company":{"name":"Smart Example"}}],"totalFound":1},
 "https://example.wd1.myworkdayjobs.com/wday/cxs/example/External/jobs":{"total":1,"jobPostings":[{"title":"Inventory Coordinator","locationsText":"Springfield","externalPath":"/job/5"}]},
 "https://remoteok.com/api":[{"position":"Inventory Coordinator","company":"Open Example","location":"United States","url":"https://example.com/jobs/6","salary_min":80000,"salary_max":90000}],
 "https://remotive.com/api/remote-jobs":{"jobs":[]},
 "https://jobicy.com/api/v2/remote-jobs?count=50":{"jobs":[{"jobTitle":"Inventory Coordinator","companyName":"Jobicy Example","jobGeo":"United States","url":"https://example.com/jobs/7","salaryMin":80000,"salaryMax":90000}]},
 "https://www.arbeitnow.com/api/job-board-api":{"_http_error":403},
 "https://himalayas.app/jobs/api":{"jobs":[]},
 "https://weworkremotely.com/remote-jobs.rss":"<rss><channel><item><title>RSS Example: Inventory Coordinator</title><link>https://example.com/jobs/8</link><region>United States</region></item></channel></rss>"
 }
 # Distinct companies prevent the test fixture itself from collapsing different listings.
 af["https://api.lever.co/v0/postings/example?mode=json"][0]["company"]="unused"
 run("ats_scan.py",root/"runs/ats","--fixture",save("runs/ats_fixture.json",af))
 ah=load("runs/ats/hits.json")
 check(len(ah)>=5,"ATS connectors return matching jobs")
 check(any(s["source"]=="arbeitnow" and s["http"]==403 for s in load("runs/ats/source_status.json")),"ATS source failure recorded")
 run("ats_scan.py",root/"runs/ats","--refresh-boards")
 check(load("boards.json")["live"]["greenhouse"]==["example"],"board refresh keeps live board")

 descriptions={
 "indeed:1111111111111111":"Manage inventory and purchasing.",
 "indeed:2222222222222222":"Manage inventory. A bachelor's degree is required.",
 "indeed:3333333333333333":"Manage inventory.",
 "indeed:4444444444444444":"Plan stock.",
 "linkedin:100000001":"Manage inventory and purchasing.",
 "linkedin:100000002":"Active security clearance required."
 }
 for c in alerts:c["description"]=descriptions[c["id"]]
 alerts.append({"title":"Inventory Coordinator","company":"Far Away Example","location":"Elsewhere","url":"https://example.com/far","description":"Manage inventory.","platform":"ats"})
 combined=save("runs/combined.json",alerts+li)
 run("prefilter_fresh.py","--cards",combined,"--out",root/"runs/fresh.json")
 run("bulk_triage.py","--cards",root/"runs/fresh.json","--out",root/"runs/judgments.json","--candidates",root/"runs/candidates.json")
 js=load("runs/judgments.json")
 for c in load("runs/candidates.json"):
  js.append({"id":c["id"],"category":c["category"],"components":{k:8 for k in ["skill_match","pay","location","entry_accessibility","skill_stacking"]},"status":"to_apply","reason":"Synthetic verified match"})
 save("runs/judgments.json",js)
 run("score_decide.py","--cards",root/"runs/fresh.json","--judgments",root/"runs/judgments.json","--out",root/"runs/decisions.json")
 dec={d["id"]:d for d in load("runs/decisions.json")}
 check(dec["indeed:1111111111111111"]["status"]=="to_apply","qualified job selected: "+str(dec["indeed:1111111111111111"]))
 check(dec["indeed:2222222222222222"]["status"]=="manual_review","degree goes to manual review")
 check(dec["indeed:3333333333333333"]["status"]=="skipped","low pay skipped")
 check(dec["linkedin:100000002"]["status"]=="manual_review","clearance goes to manual review")
 check(any(d["company"]=="Far Away Example" and d["status"]=="skipped" for d in dec.values()),"outside location skipped")
 total=len(dec)
 run("bulk_append.py","--decisions",root/"runs/decisions.json","--dry-run")
 with (root/"application_log.csv").open() as f:check(len(list(csv.DictReader(f)))==0,"dry run does not append")
 run("bulk_append.py","--decisions",root/"runs/decisions.json")
 run("bulk_append.py","--decisions",root/"runs/decisions.json")
 with (root/"application_log.csv").open() as f:check(len(list(csv.DictReader(f)))==total,"bulk append is idempotent")
 run("parse_alerts.py",assets/"synthetic_indeed_alert.html","--out",root/"runs/again.json")
 check(load("runs/again.json")==[],"email parser deduplicates against log")

 resume=root/"runs/resume.md";cover=root/"runs/cover.md"
 resume.write_text("# Alex Example\n\n## Experience\n- Managed inventory and purchasing.\n")
 cover.write_text("Dear Example Warehouse,\n\nI am applying for the Inventory Coordinator position.\n\nAlex Example\n")
 args=["--decisions",root/"runs/decisions.json","--id","indeed:1111111111111111","--resume",resume,"--cover",cover]
 resume.write_text("# Alex Example\nRestrictedCredential\n")
 check(run("build_package.py",*args,ok=False).returncode==1,"never_claim blocks package")
 resume.write_text("# Alex Example\n\n## Experience\n- Managed inventory and purchasing.\n")
 run("build_package.py",*args)
 pdfs=list((root/"applications").glob("*/*.pdf"))
 check(len(pdfs)==2 and all(p.read_bytes().startswith(b"%PDF") for p in pdfs),"two PDFs created")
 if shutil.which("pdftotext"):
  for p in pdfs:
   txt=subprocess.run(["pdftotext",str(p),"-"],capture_output=True,text=True)
   check(txt.returncode==0 and "Alex Example" in txt.stdout,"PDF text readable")

 d=dec["indeed:1111111111111111"]
 logargs=["append","indeed","general",d["title"],d["company"],d["location"],d["url"],str(d["score"]),"applied","Synthetic test submission"]
 check(run("log.py",*logargs,ok=False).returncode!=0,"applied requires confirmation")
 check(run("log.py","preapply","--url",d["url"],"--company",d["company"],"--title",d["title"]).returncode==0,"preapply allows new application")
 run("log.py","--confirmation","Synthetic application received",*logargs)
 check(run("log.py","--confirmation","again",*logargs,ok=False).returncode!=0,"duplicate application refused")
 check(run("log.py","check",d["url"]).returncode==0,"log check finds URL")
 check(run("log.py","check","Example Warehouse|Inventory Coordinator").returncode==0,"log check finds name")
 check(run("log.py","check","|Inventory Coordinator",ok=False).returncode==1,"blank company does not match")
 check(run("build_package.py",*args,ok=False).returncode!=0,"cannot package already applied job")

 def log_lines():
  p=root/"application_log.csv"
  return len(p.read_text().splitlines()) if p.exists() else 0
 def score_args(score,suffix):
  return ["append","indeed","general","Title","Score Test Co","Springfield","https://example.com/score/"+suffix,score,"found","score test"]
 before=log_lines()
 for bad,suffix in (("abc","abc"),("11","11"),("-1","minus")):
  check(run("log.py",*score_args(bad,suffix),ok=False).returncode!=0,"invalid score refused: "+bad)
 check(log_lines()==before,"invalid scores append nothing")
 for good,suffix in (("","empty"),("7.5","decimal"),("0","zero"),("10","ten")):
  run("log.py",*score_args(good,suffix))
 check(log_lines()==before+4,"valid scores including empty and decimals append")

 def url_args(url):
  return ["append","indeed","general","Title","URL Test Co","Springfield",url,"5","found","url test"]
 before=log_lines()
 for bad in ("not a url","","javascript:alert(1)"):
  r=run("log.py",*url_args(bad),ok=False)
  check(r.returncode!=0 and "Invalid URL" in (r.stdout+r.stderr),"invalid URL refused: "+repr(bad))
 check(log_lines()==before,"invalid URLs append nothing")
 for good in ("http://example.com/job/1","https://example.com/job/2"):
  run("log.py",*url_args(good))
 check(log_lines()==before+2,"valid http and https URLs append")
 bad_decisions=save("runs/bad_url_decisions.json",[
  {"status":"skipped","category":"general","title":"Bad URL Job","company":"URL Bulk Co","location":"Springfield","url":"not a url","score":"1","reason":"bad url","platform":"indeed"}])
 before=log_lines()
 r=run("bulk_append.py","--decisions",bad_decisions,ok=False)
 check(r.returncode!=0 and "Invalid URL" in (r.stdout+r.stderr),"bulk_append refuses invalid URL")
 check(log_lines()==before,"bulk_append invalid URL appends nothing")

 notes=save("runs/notes.json",{"sign_in_blocks":[],"resume_gaps":[],"source_notes":[]})
 r=run("run_summary.py","--decisions",root/"runs/decisions.json","--notes",notes,"--out",root/"runs/summary.md")
 check("Applied: 1" in r.stdout and "Resume gaps:" in r.stdout,"run summary")


 # Setup cards, importer, and profile checks in a separate synthetic workspace.
 sr=temp/"setup-workspace"
 run(init,sr)
 def sload(n):return json.loads((sr/n).read_text())
 def ssave(n,d):
  p=sr/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2));return p
 def sc(script,*args,ok=True):return run(sr/"tools"/script,*args,ok=ok)
 def card_apply(reply,*args,ok=True):
  f=sr/"inbox/reply.txt";f.write_text(reply)
  return sc("setup_cards.py","apply",f,*args,ok=ok)
 check((sr/"tools/setup_cards.json").read_bytes()==(P/"jobkit-setup/scripts/setup_cards.json").read_bytes(),"setup cards installed")
 for name in ("import_form.py","build_setup_cards.py","setup_cards.py","profile_check.py","skill_crossover.py"):
  check((sr/"tools"/name).is_file(),"installed "+name)
 sc("build_setup_cards.py",temp/"rebuilt_cards.json")
 check(json.loads((temp/"rebuilt_cards.json").read_text())==sload("tools/setup_cards.json"),"generated setup cards match packaged data")

 r=sc("profile_check.py","--json",ok=False)
 report={p["profile"]:p for p in json.loads(r.stdout)["profiles"]}
 check(r.returncode==1 and report["master"]["status"]=="incomplete","blank master profile is incomplete")
 check(set(report)=={"master","indeed","linkedin"} and report["indeed"]["status"]=="not checked yet" and report["linkedin"]["status"]=="not checked yet","missing board snapshots are not checked")

 first=json.loads(sc("setup_cards.py","next").stdout)
 check(first["kind"]=="card" and first["id"]=="resume_source" and 1<=len(first["questions"])<=8,"first setup card")
 before=sload("onboarding.json")
 card_apply("Start from scratch","--dry-run")
 check(sload("onboarding.json")==before,"setup card dry run writes nothing")
 card_apply("Start from scratch")
 check(sload("onboarding.json")["resume_source"]=="from_scratch","setup card answer saved")
 chat=sc("setup_cards.py","next").stdout
 check("1. What name may appear" in chat,"chat group is a numbered list")
 ambiguous=card_apply("Alex Example\nSpringfield",ok=False)
 check(ambiguous.returncode==3 and "Alex Example" not in (sr/"master_resume.md").read_text(),"ambiguous reply writes nothing")
 card_apply("1. Alex Example\n2) Springfield, Example State\n3: 555-0100\nresume.contact.email: alex@example.com\n5. Inventory coordinator who manages inventory, purchasing, and supplier records.")
 md=(sr/"master_resume.md").read_text()
 check("Alex Example" in md and "alex@example.com" in md and "supplier records" in md,"numbered and keyed replies saved")
 st=json.loads(sc("setup_cards.py","status").stdout)
 check(st["required_standard_answers_missing"]>0 and st["pending_card"] is None,"setup status reports remaining fields")

 nxt=json.loads(sc("setup_cards.py","next").stdout)
 check(nxt["id"]=="resume_links_history","next card skips answered questions")
 card_apply("skip")
 check("resume.no_work_history" in json.loads(sc("setup_cards.py","status").stdout)["skipped_unanswered"],"skipped questions recorded")
 sc("setup_cards.py","reset")
 st=json.loads(sc("setup_cards.py","status").stdout)
 check(st["skipped_unanswered"]==[] and "Alex Example" in (sr/"master_resume.md").read_text(),"reset clears skips and keeps answers")

 def reach(card_id):
  for _ in range(120):
   c=json.loads(sc("setup_cards.py","next","--json").stdout)
   if c.get("done"):break
   if c["id"]==card_id:return c
   card_apply("skip")
  raise AssertionError("Could not reach setup card "+card_id)
 reach("resume_education_none")
 card_apply("No")
 check("No education" not in (sr/"master_resume.md").read_text(),"plain no answers positive education question")
 ed=(sr/"master_resume.md").read_text().split("## Education",1)[1].split("\n## ",1)[0]
 check("None." in ed,"plain no stores no education")

 reach("search_boards")
 card_apply("search.boards_reviewed=none")
 check(sload("onboarding.json")["boards_reviewed"] is True,"no company boards counts as reviewed")
 reach("accounts_platforms")
 card_apply("preferences.platforms=indeed\npreferences.platforms=linkedin\npreferences.alert_source=bot_inbox\npreferences.application_email_same_as_alerts=no")
 check(sload("standard_answers.json")["preferences"]["alert_source"]=="bot_inbox","setup cards preserve bot inbox alert option")
 reach("accounts_employer_email")
 card_apply("employer@example.com")
 check(sload("standard_answers.json")["preferences"]["employer_account_email"]=="employer@example.com","employer account email saved to official field")

 imp=ssave("inbox/import.json",{"identity.email":"alex@example.com","identity.preferred_name":"", "search.boards_reviewed":"none","profile_confirmed":True})
 r=sc("import_form.py",imp)
 check(sload("standard_answers.json")["identity"]["email"]=="alex@example.com" and sload("standard_answers.json")["identity"]["preferred_name"] is None,"importer merges answers and ignores blanks")
 imp=ssave("inbox/import.json",{"preferences.account_creation":" ","identity.email":" ","preferences.employer_account_email":"not-an-email"})
 sc("import_form.py",imp)
 check(sload("standard_answers.json")["preferences"]["employer_account_email"]=="employer@example.com","invalid employer email rejected")
 imp=ssave("inbox/import.json",{"search.boards_reviewed":"none","onboarding":{}})
 o=sload("onboarding.json");o["boards_reviewed"]=None;ssave("onboarding.json",o)
 sc("import_form.py",imp)
 check(sload("onboarding.json")["boards_reviewed"] is True,"importer accepts no company boards")
 check(sload("onboarding.json")["profile_confirmed"] is False,"setup cards and importer never confirm profile")
 check(not list((sr/"inbox").glob("tmp*.json")),"temporary import files removed")

 # Complete synthetic profile and board snapshots.
 import datetime
 (sr/"master_resume.md").write_text("""# Alex Example

## Contact
- Name: Alex Example
- City and region for resume: Springfield, Example State
- Phone: 555-0100
- Email: alex@example.com
- Public links (LinkedIn, portfolio, code hosting, website): None

## Professional Summary
Inventory coordinator who manages inventory, purchasing, and supplier records for warehouses.

## Work Experience (Canonical)
### Role 1
- Employer: Example Warehouse
- Exact title: Inventory Coordinator
- Start date: 2020-01
- End date: Present
- Verified responsibilities and achievements:
  - Managed inventory and purchasing.

## Skills
- Operations: inventory, purchasing

## Education
### School 1
- Institution: Example College
- Credential or coursework: Certificate

## Certifications and Licenses
- None

## Verified Extras
None

## Never Claim
- RestrictedCredential

## Needs Confirmation
- UnconfirmedSkill
""")
 populate(sr)
 a2=sload("standard_answers.json")
 o=sload("onboarding.json");o["profile_confirmed"]=True;ssave("onboarding.json",o)
 r=sc("profile_check.py","--json",ok=False)
 report={p["profile"]:p for p in json.loads(r.stdout)["profiles"]}
 check(report["master"]["status"]=="complete","complete synthetic master: "+str(report["master"]["issues"]))
 snap={"checked_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),
  "headline":"Inventory Coordinator",
  "summary":"Inventory coordinator who manages inventory, purchasing, and supplier records for warehouses.",
  "work_history":[{"title":"Inventory Coordinator","company":"Example Warehouse","location":"Springfield","start":"2020-01","end":"Present","description":"Managed inventory and purchasing."}],
  "education":[{"school":"Example College","degree":"Certificate","field":"","start":"","end":""}],
  "skills":["inventory","purchasing"],"certifications":[],"location":"Springfield",
  "preferences":{"job_titles":["Inventory Coordinator"]},"resume_uploaded":True,"visibility":"public"}
 ssave("profiles/indeed.json",dict(snap,platform="indeed"))
 ssave("profiles/linkedin.json",dict(snap,platform="linkedin"))
 before={str(p):p.read_bytes() for p in [sr/"master_resume.md",sr/"standard_answers.json",sr/"profiles/indeed.json"]}
 r=sc("profile_check.py","--json",ok=False)
 check(r.returncode==0 and json.loads(r.stdout)["overall"]=="complete","complete profiles pass: "+r.stdout)
 bad=dict(snap,platform="indeed",summary="",skills=["inventory","RestrictedCredential","UnconfirmedSkill","Welding"])
 ssave("profiles/indeed.json",bad)
 r=sc("profile_check.py","--json","--platform","indeed",ok=False)
 b=json.loads(r.stdout)["profiles"][1]
 check(r.returncode==1 and b["status"]=="incomplete","incomplete board profile flagged")
 check(b["skills"]["verified_missing_on_board"]==["purchasing"] and b["skills"]["board_not_in_master"]==["Welding"]
  and b["skills"]["never_claim_on_board"]==["RestrictedCredential"] and b["skills"]["needs_confirmation_on_board"]==["UnconfirmedSkill"],"board skill gaps and restricted claims flagged")
 ssave("profiles/linkedin.json",{"platform":"linkedin"})
 r=sc("profile_check.py","--json","--platform","linkedin",ok=False)
 check(r.returncode==1 and any(i["item"]=="snapshot fields" for i in json.loads(r.stdout)["profiles"][1]["issues"]),"uncaptured snapshot fields flagged")
 (sr/"profiles/linkedin.json").write_text("{bad json")
 r=sc("profile_check.py","--json","--platform","linkedin",ok=False)
 check(r.returncode==1 and json.loads(r.stdout)["profiles"][1]["status"]=="incomplete","invalid snapshot flagged")
 a2=sload("standard_answers.json")
 a2["preferences"]["platforms"]=["indeed","linkedin","glassdoor"];ssave("standard_answers.json",a2)
 r=sc("profile_check.py","--json","--stale-days","0",ok=False)
 check("glassdoor" in [p["profile"] for p in json.loads(r.stdout)["profiles"]],"enabled Glassdoor profile checked")
 check((sr/"master_resume.md").read_bytes()==before[str(sr/"master_resume.md")],"profile check does not edit master profile")

 # Skill crossover and deferred jobs.
 a2=load("standard_answers.json")
 a2["education"]["skill_years"].update(RestrictedCredential=1,UnconfirmedSkill=1,Excel=1)
 save("standard_answers.json",a2)
 def job(n,title,desc=None,**kw):
  c={"id":"x"+str(n),"title":title,"company":"Crossover Example "+str(n),"location":"Springfield",
     "url":"https://example.com/crossover/"+str(n),"platform":"ats","salary":"$90,000 - $100,000 a year"}
  if desc is not None:c["description"]=desc
  c.update(kw);return c
 xcards=[
  job(1,"Operations Associate","Manage inventory and purchasing."),
  job(2,"Office Assistant","Manage inventory. Excellent communication."),
  job(3,"Store Associate"),
  job(4,"Store Intern","Manage inventory and purchasing."),
  job(5,"Logistics Assistant","Manage inventory and purchasing.",salary="$10 an hour"),
  job(6,"Warehouse Assistant","Manage inventory and purchasing."),
  job(7,"Dispatch Assistant","RestrictedCredential and UnconfirmedSkill."),
  job(8,"Shipping Assistant")]
 save("runs/x.json",xcards)
 run("bulk_triage.py","--cards",root/"runs/x.json","--out",root/"runs/xj.json","--candidates",root/"runs/xc.json")
 xj={j["id"]:j for j in load("runs/xj.json")}
 xc={c["id"]:c for c in load("runs/xc.json")}
 check(set(xc)=={"x1","x3","x6","x8"},"triage keeps crossover and pending cards: "+str(sorted(xc)))
 check(xc["x3"].get("crossover_pending") is True and xc["x1"].get("skill_crossover")==["inventory","purchasing"],"triage marks crossover and pending cards")
 check(all(xj[k]["status"]=="skipped" for k in ("x2","x4","x5","x7")),"triage skips nonoverlap, excluded, low-pay, and restricted-only cards")
 cfg=load("job_configs/general.json")
 def judgment(cid,status):
  return {"id":cid,"category":"general","components":{k:9 for k in cfg["scoring_weights"]},"status":status,"reason":"Synthetic review"}
 save("runs/xdecisions_in.json",[judgment("x1","to_apply"),judgment("x6","skipped")])
 xargs=["--cards",root/"runs/x.json","--judgments",root/"runs/xdecisions_in.json","--out",root/"runs/xdecisions.json"]
 run("score_decide.py",*xargs)
 xd={d["id"]:d for d in load("runs/xdecisions.json")}
 check(xd["x1"]["status"]=="manual_review" and xd["x1"]["reason"].startswith("skill crossover:") and xd["x1"]["skill_crossover"]==["inventory","purchasing"],"crossover never auto-applies")
 check(all(xd[k]["status"]=="skipped" for k in ("x2","x4","x5","x6","x7")),"crossover respects hard rules and reviewer skips: "+str({k:(v["status"],v["reason"]) for k,v in xd.items()}))
 check("x3" not in xd and "x8" not in xd and {d["id"] for d in load("runs/xdecisions.crossover_deferred.json")}=={"x3","x8"},"cards without descriptions deferred")
 run("bulk_append.py","--decisions",root/"runs/xdecisions.json")
 r=run("bulk_append.py","--decisions",root/"runs/xdecisions.json")
 with (root/"application_log.csv").open() as f:
  urls=[row["url"] for row in csv.DictReader(f)]
 check(urls.count(xcards[0]["url"])==1 and xcards[2]["url"] not in urls and xcards[7]["url"] not in urls,"crossover logged once and deferred jobs unlogged")
 r=run("run_summary.py","--decisions",root/"runs/xdecisions.json","--out",root/"runs/xsummary.md")
 check("Skill crossover: 1 (1 in manual review" in r.stdout and "Skill crossover not checked yet (description unavailable, not logged): 2" in r.stdout,"summary reports crossover and deferred jobs")
 deferred=load("runs/xdecisions.crossover_deferred.json")
 check(all(d.get("salary")=="$90,000 - $100,000 a year" for d in deferred),"deferred cards retain original details")
 for d in deferred:
  d["description"]="Manage inventory and purchasing." if d["id"]=="x3" else "Deliver packages."
 save("runs/xdeferred.json",deferred)
 run("prefilter_fresh.py","--cards",root/"runs/xdeferred.json","--out",root/"runs/xlater.json")
 check(len(load("runs/xlater.json"))==2,"deferred cards remain available to later runs")
 run("score_decide.py","--cards",root/"runs/xlater.json","--judgments",save("runs/empty.json",[]),"--out",root/"runs/xlater_decisions.json")
 later={d["id"]:d for d in load("runs/xlater_decisions.json")}
 check(later["x3"]["status"]=="manual_review" and later["x8"]["status"]=="skipped" and load("runs/xlater_decisions.crossover_deferred.json")==[],"deferred cards decided after descriptions arrive")
 cfg["skill_crossover"]={"enabled":False,"min_overlap":2};save("job_configs/general.json",cfg)
 run("score_decide.py","--cards",save("runs/xoff.json",[job(9,"Operations Associate","Manage inventory and purchasing.")]),
     "--judgments",save("runs/xoffj.json",[judgment("x9","to_apply")]),"--out",root/"runs/xoffd.json")
 check(load("runs/xoffd.json")[0]["status"]=="skipped","disabling crossover restores skipping")
 cfg["skill_crossover"]={"enabled":True,"min_overlap":2};save("job_configs/general.json",cfg)

 af["https://boards-api.greenhouse.io/v1/boards/example/jobs?content=true"]["jobs"].extend([
  {"title":"Operations Associate","location":{"name":"Springfield"},"absolute_url":"https://example.com/ats/cross","content":"<p>Manage inventory and purchasing.</p>"},
  {"title":"Office Assistant","location":{"name":"Springfield"},"absolute_url":"https://example.com/ats/none","content":"<p>Answer telephones.</p>"},
  {"title":"Operations Helper","location":{"name":"Elsewhere"},"absolute_url":"https://example.com/ats/far","content":"<p>Manage inventory and purchasing.</p>"}])
 r=run("ats_scan.py",root/"runs/atsx","--fixture",save("runs/atsx_fixture.json",af))
 ax={c["url"] for c in load("runs/atsx/hits.json")}
 check("https://example.com/ats/cross" in ax and "https://example.com/ats/none" not in ax and "https://example.com/ats/far" not in ax and "crossover candidates kept" in r.stdout,"ATS scan keeps eligible crossover jobs only")

 # The setup skill alone can initialize a workspace from its fallback bundle.
 alone=temp/"alone";shutil.copytree(P/"jobkit-setup",alone/"jobkit-setup",ignore=shutil.ignore_patterns("__pycache__"))
 ar=temp/"alone-workspace"
 run(alone/"jobkit-setup/scripts/init_workspace.sh",ar)
 check((ar/"tools/setup_cards.json").is_file() and (ar/"tools/profile_check.py").is_file() and (ar/"tools/skill_crossover.py").is_file(),"fallback bundle installs all new tools")
 for bundle_file in sorted((P/"jobkit-setup/assets/bundle").rglob("*")):
  if bundle_file.is_file() and "__pycache__" not in bundle_file.parts:
   original=P/bundle_file.relative_to(P/"jobkit-setup/assets/bundle")
   if not original.is_file() or original.read_bytes()!=bundle_file.read_bytes():
    raise AssertionError("Fallback bundle differs: "+str(bundle_file))
 check(True,"fallback bundle matches source skills")
 for sk,name in (("jobkit-profile-check","profile_check.py"),("jobkit-score-decide","skill_crossover.py"),("jobkit-ats-sweep","ats_scan.py")):
  check((P/"jobkit-setup/assets/bundle"/sk/"scripts"/name).is_file(),"fallback bundle contains "+name)


 m=root/"master_resume.md";m.chmod(0o644);m.write_text(m.read_text()+"\nChanged synthetic content.\n")
 check(run("validate_setup.py",ok=False).returncode==1,"changed master requires reconfirmation")
 print(f"ALL TESTS PASSED: {count} checks")
finally:
 shutil.rmtree(temp,ignore_errors=True)
