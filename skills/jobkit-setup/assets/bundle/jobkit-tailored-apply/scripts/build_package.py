#!/usr/bin/env python3
"""Build uniquely named PDF resume and cover letter from reviewed Markdown drafts.
Checks the setup gate, duplicate applications, placeholders, and never_claim terms.
Usage:
 build_package.py --decisions RUN/decisions.json --id ID --resume DRAFT_RESUME.md --cover DRAFT_COVER.md
Use --check-only to check drafts without creating files.
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import textwrap, unicodedata
from validate_setup import require_ready
import log

def slug(s,n=48):
 s=unicodedata.normalize("NFKD",str(s)).encode("ascii","ignore").decode()
 return re.sub(r"[^A-Za-z0-9]+","_",s).strip("_")[:n] or "Unknown"

def pdf_bytes(markdown):
 replacements={"–":"-","—":"-","‘":"'","’":"'","“":'"','”':'"',"•":"-","…":"...","\u00a0":" "}
 warnings=set()
 def encode(s):
  out=""
  for ch in s:
   ch=replacements.get(ch,ch)
   try:ch.encode("cp1252");out+=ch
   except UnicodeEncodeError:
    folded=unicodedata.normalize("NFKD",ch).encode("ascii","ignore").decode()
    if not folded:warnings.add(ch)
    out+=folded or "?"
  return out
 pages=[];page=[];y=742
 def newline(amount):
  nonlocal y,page
  y-=amount
  if y<50:
   pages.append(page);page=[];y=742
 for raw in markdown.splitlines():
  line=raw.strip()
  if not line:
   newline(7);continue
  level=len(line)-len(line.lstrip("#"))
  heading=level>0 and line[level:level+1]==" "
  if heading:line=line[level:].strip()
  line=re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)",r"\1 (\2)",line)
  line=line.replace("**","").replace("__","")
  if line.startswith(("- ","* ")) and not heading:line="- "+line[2:]
  size=17 if heading and level==1 else (12.5 if heading else 10.5)
  width=int(500/(size*.50))
  for part in textwrap.wrap(line,width=width,break_long_words=True,break_on_hyphens=False) or [""]:
   page.append((size,heading,y,encode(part)))
   newline(size+4)
 if page or not pages:pages.append(page)
 objects=[]
 def add(data):
  objects.append(data);return len(objects)
 add(b"") # catalog
 add(b"") # pages
 f1=add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
 f2=add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
 kids=[]
 for pg in pages:
  stream=bytearray()
  for size,bold,yy,text in pg:
   b=text.encode("cp1252").replace(b"\\",b"\\\\").replace(b"(",b"\\(").replace(b")",b"\\)")
   stream.extend(f"BT /F{2 if bold else 1} {size} Tf 50 {yy:.1f} Td (".encode()+b+b") Tj ET\n")
  content=add(b"<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+bytes(stream)+b"\nendstream")
  pid=add(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 {f1} 0 R /F2 {f2} 0 R >> >> /Contents {content} 0 R >>".encode())
  kids.append(pid)
 objects[0]=b"<< /Type /Catalog /Pages 2 0 R >>"
 objects[1]=f"<< /Type /Pages /Count {len(kids)} /Kids [".encode()+b" ".join(f"{k} 0 R".encode() for k in kids)+b"] >>"
 data=bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
 offsets=[]
 for i,obj in enumerate(objects,1):
  offsets.append(len(data));data.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
 xref=len(data)
 data.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
 for off in offsets:data.extend(f"{off:010d} 00000 n \n".encode())
 data.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
 return bytes(data),len(pages),sorted(warnings)

def main():
 ap=parser(__doc__)
 ap.add_argument("--decisions",required=True)
 ap.add_argument("--id",required=True)
 ap.add_argument("--resume",required=True)
 ap.add_argument("--cover",required=True)
 ap.add_argument("--user-approved",action="store_true",help="user explicitly approved this specific job")
 ap.add_argument("--check-only",action="store_true")
 a=ap.parse_args()
 root=root_of(a);require_ready(root)
 ds=[d for d in load(a.decisions) if str(d.get("id"))==a.id]
 if len(ds)!=1:raise SystemExit("Decision id not found or not unique")
 d=ds[0]
 if d["status"]!="to_apply" and not a.user_approved:
  raise SystemExit("Only to_apply jobs may be packaged without specific user approval.")
 cfg=configs(root).get(d.get("category"))
 if not cfg:raise SystemExit("Decision category is not active")
 if float(d.get("score") or 0)<float(cfg["min_auto_apply_score"]) and not a.user_approved:
  raise SystemExit("Decision is below the configured threshold")
 prior=log.matches(read_log(root),d.get("company"),d.get("title"),d.get("url"),fuzzy=True)
 if any(r["status"]=="applied" for r in prior):
  raise SystemExit("Already applied or similar application exists; review the log.")
 resume=Path(a.resume).read_text(encoding="utf-8")
 cover=Path(a.cover).read_text(encoding="utf-8")
 ans=load(root/"standard_answers.json")
 edu=ans.get("education") or {}
 errors=[]
 for name,t in (("resume",resume),("cover letter",cover)):
  if not t.strip():errors.append(name+" is empty")
  if re.search(r"\{\{.*?\}\}|\[(?:TODO|INSERT|YOUR)[^\]]*\]",t,re.I|re.S):
   errors.append(name+" contains placeholders")
  for term in list(edu.get("never_claim") or [])+list(edu.get("needs_confirmation") or []):
   if isinstance(term,str) and has(t,term):
    errors.append(f"{name} mentions restricted or unconfirmed term: {term}")
 if d.get("company") and not has(cover,d["company"]):
  errors.append("cover letter does not name the target company")
 if errors:
  for e in errors:print("ERROR: "+e,file=sys.stderr)
  return 1
 rb,rp,rw=pdf_bytes(resume);cb,cp,cw=pdf_bytes(cover)
 if rp>2:print(f"WARNING: resume is {rp} pages")
 if cp>1:print(f"WARNING: cover letter is {cp} pages")
 if rw or cw:
  print("ERROR: PDF cannot represent these characters: "+ " ".join(sorted(set(rw+cw)))+
        ". Render Unicode PDFs with another installed renderer and verify them.",file=sys.stderr)
  return 1
 if a.check_only:
  print(f"CHECK OK: resume {rp} page(s), cover letter {cp} page(s)")
  return 0
 ident=ans["identity"]
 name=slug((ident.get("preferred_name") if ident.get("preferred_name") not in (None,"","none","None") else
            str(ident["legal_first_name"])+" "+str(ident["legal_last_name"])))
 date=now(root).date().isoformat()
 base=slug(d["company"])+"_"+slug(d["title"])+"_"+date
 folder=root/"applications"/base
 i=2
 while folder.exists():
  folder=root/"applications"/(base+"_"+str(i));i+=1
 folder.mkdir(parents=True)
 suffix=folder.name
 resume_name=f"{name}_Resume_{suffix}.pdf"
 cover_name=f"{name}_Cover_Letter_{suffix}.pdf"
 (folder/"resume.md").write_text(resume,encoding="utf-8")
 (folder/"cover_letter.txt").write_text(cover,encoding="utf-8")
 (folder/resume_name).write_bytes(rb)
 (folder/cover_name).write_bytes(cb)
 for stem,t in (("resume",resume),("cover_letter",cover)):
  body=html.escape(t)
  (folder/(stem+".html")).write_text('<!doctype html><meta charset="utf-8"><title>'+html.escape(stem)+'</title><body><pre style="white-space:pre-wrap;font-family:Arial,sans-serif">'+body+"</pre></body>\n",encoding="utf-8")
 (folder/"notes.md").write_text(
  f"# Application notes\n\n- Company: {d['company']}\n- Title: {d['title']}\n- URL: {d['url']}\n"
  f"- Platform: {d.get('platform','')}\n- Score: {d['score']}\n- Decision: {d['status']}\n"
  f"- Reason: {d['reason']}\n- Resume: {resume_name}\n- Cover letter: {cover_name}\n"
  "- Status: package ready; not submitted\n\n## Unanswered questions\n\n## Submission confirmation\n",encoding="utf-8")
 log.append(root,[d.get("platform") or "unknown",d.get("category"),d["title"],d["company"],d["location"],d["url"],d["score"],"package_ready","Created "+str(folder.relative_to(root))])
 print(folder)
 print(folder/resume_name)
 print(folder/cover_name)
 return 0

if __name__=="__main__":
 sys.exit(main())
