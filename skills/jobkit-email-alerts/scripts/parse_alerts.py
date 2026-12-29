
#!/usr/bin/env python3
"""Extract jobs from Indeed and LinkedIn alert emails and deduplicate them.
Accepts .html, .txt, .eml, .json files, directories, or - for stdin.
JSON input: an object or list with id, from, subject, html, text/body.
Writes fresh job cards to --out and a parsing report beside it (.report.json).
"""
import sys
from pathlib import Path
_here = Path(__file__).resolve().parent
for _p in (_here, _here.parent, _here.parent.parent / "jobkit-setup" / "scripts"):
    if (_p / "common.py").is_file():
        sys.path.insert(0, str(_p))
        break
from common import *

import base64, email
from email import policy
from html.parser import HTMLParser
from urllib.parse import unquote

VOID={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
BLOCK={"p","div","td","tr","table","li","ul","ol","h1","h2","h3","h4","h5","h6","br","section","article","header","footer"}
GENERIC=re.compile(r"^(view( this)?( job| jobs| details| all jobs)?|see( this)?( job| details| more)?|apply( now)?|easily apply|easy apply|learn more|click here|job details|view job details|see all jobs|view all jobs|save job|actively hiring|unsubscribe|new|be an early applicant)$",re.I)
PAY=re.compile(
 r"(?:(?:USD|EUR|GBP|CAD|AUD|INR|\$|€|£|₹)\s*)"
 r"\d[\d,]*(?:\.\d+)?\s*[kK]?"
 r"(?:\s*(?:-|–|—|to)\s*(?:USD|EUR|GBP|CAD|AUD|INR|\$|€|£|₹)?\s*\d[\d,]*(?:\.\d+)?\s*[kK]?)?"
 r"(?:\s*(?:an?|per|/)\s*(?:hour|hr|h|year|yr|annum|month|mo|week|wk|day)\b)?"
 r"(?:\s*(?:USD|EUR|GBP|CAD|AUD)\b)?",re.I)
NOISE=re.compile(r"^(easily apply|easy apply|actively (?:hiring|reviewing)|new|just posted|posted .*|\d+\s*(?:day|days|hour|hours|minute|minutes|week|weeks) ago|be an early applicant|promoted|sponsored|urgent hiring|hiring multiple candidates|view job|apply now|full-time|part-time|contract|\d+ (?:company alumni|connections?).*|your profile matches.*)$",re.I)
URL=re.compile(r"https?://[^\s<>\]\)\"']+",re.I)

class Node:
 def __init__(self,tag="",attrs=None,parent=None):
  self.tag=tag;self.attrs=dict(attrs or []);self.parent=parent;self.children=[]
 def walk(self):
  yield self
  for c in self.children:
   if isinstance(c,Node):yield from c.walk()

class Tree(HTMLParser):
 def __init__(self,s):
  super().__init__(convert_charrefs=True)
  self.root=Node("root");self.cur=self.root;self.feed(s);self.close()
 def handle_starttag(self,tag,attrs):
  n=Node(tag,attrs,self.cur);self.cur.children.append(n)
  if tag not in VOID:self.cur=n
 def handle_startendtag(self,tag,attrs):
  self.cur.children.append(Node(tag,attrs,self.cur))
 def handle_endtag(self,tag):
  n=self.cur
  while n is not None:
   if n.tag==tag:
    if n.parent is not None:self.cur=n.parent
    return
   n=n.parent
 def handle_data(self,data):
  self.cur.children.append(data)

def lines_of(n):
 parts=[]
 def rec(x):
  if isinstance(x,str):
   parts.append(re.sub(r"\s+"," ",x));return
  if x.tag in ("script","style","head"):return
  if x.tag in BLOCK:parts.append("\n")
  for c in x.children:rec(c)
  if x.tag in BLOCK:parts.append("\n")
 rec(n)
 return [clean(x) for x in "".join(parts).splitlines() if clean(x)]

def recognized(u):
 c=canonical(u)
 k=url_key(c)
 return c if k.startswith(("indeed:","linkedin:")) else ""

def decode_link(u):
 u=html.unescape(str(u or "").strip()).rstrip(".,;")
 c=recognized(u)
 if c:return c
 # Some tracking links contain a URL-encoded destination.
 dec=u
 for _ in range(3):
  nd=unquote(dec)
  if nd==dec:break
  dec=nd
  c=recognized(dec)
  if c:return c
  for m in URL.finditer(dec):
   if m.start()>0:
    c=recognized(m.group(0))
    if c:return c

 try:
  p=urlsplit(u)
 except ValueError:
  return ""
 h=(p.hostname or "").lower()
 if indeed_host(h) or host_is(h,"linkedin.com"):
  segments=list(p.path.split("/"))+[v for vs in parse_qs(p.query).values() for v in vs]
  for seg in segments:
   if len(seg)<16:continue
   for piece in [seg]+seg.split("."):
    try:
     raw=base64.urlsafe_b64decode(piece+"="*((-len(piece))%4))
     txt=raw.decode("utf-8",errors="ignore")
    except Exception:continue
    for m in URL.finditer(txt):
     c=recognized(m.group(0))
     if c:return c
 return ""

def platform(u):
 return "indeed" if url_key(u).startswith("indeed:") else "linkedin"

def is_location(s):
 if not s:return False
 if re.search(r"\b(remote|hybrid|onsite|on-site|work from home|worldwide)\b",s,re.I):return True
 if re.fullmatch(r"[A-Za-zÀ-ÿ.' -]+,\s*[A-Za-zÀ-ÿ. -]{2,}(?:\s+\d{4,6})?(?:,\s*[A-Za-z -]+)?",s):return True
 return False

def extract(title,details,url):
 company="";location="";salary=""
 rest=[]
 for line in details:
  line=clean(URL.sub("",line)).strip(" |·-–—<>")
  if not line:continue
  if title and line.casefold()==title.casefold():continue
  if GENERIC.match(line) or NOISE.match(line):continue
  pm=PAY.search(line)
  if pm and not salary:
   salary=clean(pm.group(0))
   line=clean(line[:pm.start()]+" "+line[pm.end():]).strip(" |·,;•-–—()")
   if not line:continue
  rest.append(line)
 parts=[]
 for line in rest:
  labelled=re.match(r"^(company|employer|location|salary|pay)\s*:\s*(.*)$",line,re.I)
  if labelled:
   k,v=labelled.group(1).lower(),clean(labelled.group(2))
   if k in ("company","employer"):company=v
   elif k=="location":location=v
   elif not salary:salary=v
   continue
  parts.extend(clean(x) for x in re.split(r"\s+[|•·]\s+|\s+[-–—]\s+",line) if clean(x))
 for i,part in enumerate(parts):
  if not company:
   company=part
   continue
  if not location:
   location=part
   break
 return normalize({"id":url_key(url),"title":clean(title),"company":company,"location":location,
                   "salary":salary or None,"url":url,"platform":platform(url)})

def suspicious_tracking(u):
 try:p=urlsplit(u)
 except ValueError:return False
 h=(p.hostname or "").lower()
 if re.search(r"unsubscribe|preferences|settings|privacy|help|support|/comm/mypreferences",u,re.I):return False
 if indeed_host(h):
  return h.startswith("cts.") or "/rc/" in p.path or "/pagead/" in p.path or "/viewjob" in p.path
 if host_is(h,"linkedin.com"):
  return "/comm/jobs/" in p.path or "/jobs/" in p.path and "/search" not in p.path
 return host_is(h,"lnkd.in")

def parse_html(s):
 tree=Tree(s);root=tree.root
 anchors=[]
 unresolved=[]
 linkmap={}
 for n in root.walk():
  if n.tag!="a":continue
  href=n.attrs.get("href") or ""
  u=decode_link(href)
  text=" ".join(lines_of(n))
  if u:
   linkmap[n]=u;anchors.append((n,u,text))
  elif href and suspicious_tracking(href) and text and not GENERIC.match(text):
   unresolved.append({"text":text,"reason":"tracking link does not contain a readable job identifier"})

 def urls_in(container):
  return {linkmap[n] for n in container.walk() if n in linkmap}

 # Cache container selection per job.
 groups={}
 for n,u,t in anchors:groups.setdefault(u,[]).append((n,t))
 out=[]
 for u,items in groups.items():
  titles=[t for _,t in items if t and not GENERIC.match(clean(t))]
  if not titles:continue
  title=titles[0]
  start=next(n for n,t in items if t==title)
  container=start
  cur=start.parent
  while cur is not None and cur.tag not in ("body","html","root"):
   if len(urls_in(cur))>1:break
   ls=lines_of(cur)
   if len(ls)>14 or sum(len(x) for x in ls)>1500:break
   # Stop at footer text that shares a wrapper with the final job.
   if any(re.search(r"\b(unsubscribe|manage (?:your )?(?:job )?alerts|privacy policy)\b",x,re.I) for x in ls):break
   container=cur
   cur=cur.parent
  ls=lines_of(container)
  # Remove the title itself; retain everything else in document order.
  details=[]
  removed=False
  for l in ls:
   if not removed and l.casefold()==clean(title).casefold():
    removed=True;continue
   details.append(l)
  if not removed:
   # Title may span nested elements but normally remains one block.
   details=[l for l in details if clean(l)!=clean(title)]
  out.append(extract(title,details,url=u))
 return out,unresolved

def parse_text(s):
 s=s.replace("\r\n","\n").replace("\r","\n")
 # Normalize Markdown links into a text line followed by its URL.
 md=re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
 s=md.sub(lambda m:m.group(1)+"\n"+m.group(2),s)
 s=html.unescape(s)
 out=[];unresolved=[];buf=[]
 for raw in s.splitlines():
  line=raw.strip()
  if not line:
   # Keep a short gap, but discard introductory text across large gaps later.
   if buf and buf[-1]!="":buf.append("")
   continue
  if re.search(r"^(unsubscribe|manage (your )?(job )?alerts|privacy policy|--\s*$)",line,re.I):
   buf=[];continue
  urls=URL.findall(line)
  found=[(x,decode_link(x)) for x in urls]
  valid=[c for _,c in found if c]
  if not urls:
   buf.append(line);continue
  before=clean(URL.sub("",line)).strip(" <>:|-")
  if before:buf.append(before)
  if valid:
   # Use the nearest non-empty paragraph group, combining groups separated by one blank
   # only when the nearest group consists solely of a generic action label.
   chunks=[];cur=[]
   for x in buf:
    if x=="":
     if cur:chunks.append(cur);cur=[]
    else:cur.append(x)
   if cur:chunks.append(cur)
   data=[x for x in (chunks[-1] if chunks else []) if not GENERIC.match(x.strip(" :"))]
   if not data and len(chunks)>1:
    data=[x for x in chunks[-2] if not GENERIC.match(x.strip(" :"))]
   # Remove common introductory digest headings.
   data=[x for x in data if not re.match(r"^(your job alert|new jobs for|jobs for you|recommended jobs|here are|see all jobs|\d+ new jobs)",x,re.I)]
   if data:
    title=re.sub(r"^(title|job title)\s*:\s*","",data[0],flags=re.I)
    details=data[1:]
    if len(data)==1:
     split=re.split(r"\s+[-–—|]\s+",title)
     if len(split)>=3:title,details=split[0],split[1:]
    out.append(extract(title,details,valid[0]))
  else:
   for x,_ in found:
    if suspicious_tracking(x):
     data=[v for v in buf if v]
     unresolved.append({"text":data[0] if data else "","reason":"tracking link does not contain a readable job identifier"})
  buf=[]
 return out,unresolved

def merge(cards):
 groups={}
 for c in cards:
  k=url_key(c["url"])
  if k not in groups:
   groups[k]=dict(c)
  else:
   for field in ("title","company","location","salary","description"):
    if not groups[k].get(field) and c.get(field):groups[k][field]=c[field]
 return list(groups.values())

def read_input(path):
 raw=sys.stdin.buffer.read() if path=="-" else Path(path).read_bytes()
 name="" if path=="-" else path.lower()
 text=raw.decode("utf-8-sig",errors="replace")
 if name.endswith(".json") or (not name and text.lstrip().startswith(("{","["))):
  d=json.loads(text)
  return d if isinstance(d,list) else [d]
 if name.endswith(".eml") or re.match(r"(?is)(from|to|subject|date|mime-version|received|return-path|content-type):",text):
  msg=email.message_from_bytes(raw,policy=policy.default)
  h="";t=""
  for part in msg.walk():
   if part.get_content_disposition()=="attachment":continue
   try:
    if part.get_content_type()=="text/html":h+=part.get_content()
    elif part.get_content_type()=="text/plain":t+=part.get_content()
   except Exception:continue
  return [{"id":str(msg.get("Message-ID") or ""),"from":str(msg.get("From") or ""),"subject":str(msg.get("Subject") or ""),"html":h,"text":t}]
 return [{"html":text}] if re.search(r"<(?:html|body|a|div|table)\b",text,re.I) else [{"text":text}]

def main():
 ap=parser(__doc__)
 ap.add_argument("inputs",nargs="*")
 ap.add_argument("--out")
 ap.add_argument("--include-logged",action="store_true",help="include duplicates in output with already_logged set")
 ap.add_argument("--mark-processed",help="report.json from a completed run; mark its emails processed")
 a=ap.parse_args()
 root=root_of(a)
 statep=root/"inbox"/"processed_alerts.json"
 state=load(statep,{"messages":[]})
 if a.mark_processed:
  report=load(a.mark_processed)
  state["messages"]=list(dict.fromkeys(state["messages"]+report.get("message_keys",[])))
  save(statep,state)
  print(f"marked processed {len(report.get('message_keys',[]))}")
  return 0
 if not a.inputs or not a.out:ap.error("inputs and --out are required")
 paths=[]
 for x in a.inputs:
  if x!="-" and Path(x).is_dir():
   paths += [str(p) for p in sorted(Path(x).iterdir()) if p.is_file() and p.suffix.lower() in (".html",".htm",".txt",".eml",".json")]
  else:paths.append(x)
 jobs=[];unresolved=[];keys=[];empty=[];skipped=0
 processed=set(state["messages"])
 for p in paths:
  for m in read_input(p):
   h=m.get("html") or m.get("htmlBody") or m.get("html_body") or ""
   t=m.get("text") or m.get("textBody") or m.get("text_body") or ""
   body=m.get("body") or ""
   if isinstance(body,dict):
    h=h or body.get("html","") or ""
    t=t or body.get("text","") or ""
   elif body:
    if re.search(r"<(?:html|body|a|div|table)\b",body,re.I):h=h or body
    else:t=t or body
   ident=str(m.get("id") or m.get("messageId") or "")
   key=ident or hashlib.sha256((h+"\n"+t).encode()).hexdigest()
   if key in processed or key in keys:
    skipped+=1;continue
   keys.append(key)
   hj,hu=parse_html(h) if h else ([],[])
   tj,tu=parse_text(t) if t else ([],[])
   found=merge(hj+tj)
   for c in found:
    c["source_email_id"]=ident
   jobs.extend(found)
   un=hu or tu
   if not found:
    empty.append(key)
   unresolved.extend(dict(x,message_key=key) for x in un)
 merged=merge(jobs)
 fresh=fresh_cards(merged,root)
 if a.include_logged:
  ix=log_index(root)
  freq=Index();result=[]
  for c in merged:
   c=dict(c);c["already_logged"]=ix.seen(c) or freq.seen(c)
   freq.add_card(c);result.append(c)
  output=result
 else:output=fresh
 save(a.out,output)
 report={"message_keys":keys,"previously_processed_messages":skipped,"extracted":len(merged),
         "fresh":len(fresh),"duplicates":len(merged)-len(fresh),"unresolved_links":unresolved,
         "messages_without_jobs":empty}
 rp=Path(a.out).with_suffix(".report.json")
 save(rp,report)
 print(f"messages {len(keys)} extracted {len(merged)} fresh {len(fresh)} duplicates {len(merged)-len(fresh)} unresolved {len(unresolved)} -> {a.out}")
 return 0

if __name__=="__main__":
 sys.exit(main())
