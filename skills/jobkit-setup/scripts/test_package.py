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

 notes=save("runs/notes.json",{"sign_in_blocks":[],"resume_gaps":[],"source_notes":[]})
 r=run("run_summary.py","--decisions",root/"runs/decisions.json","--notes",notes,"--out",root/"runs/summary.md")
 check("Applied: 1" in r.stdout and "Resume gaps:" in r.stdout,"run summary")

 m=root/"master_resume.md";m.chmod(0o644);m.write_text(m.read_text()+"\nChanged synthetic content.\n")
 check(run("validate_setup.py",ok=False).returncode==1,"changed master requires reconfirmation")
 print(f"ALL TESTS PASSED: {count} checks")
finally:
 shutil.rmtree(temp,ignore_errors=True)
