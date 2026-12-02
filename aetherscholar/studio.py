"""Local-only, server-rendered research studio with explicit write boundaries."""
from __future__ import annotations
import hmac
import json
import secrets
import sqlite3
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs,urlsplit,urlencode
from .store import Store
from .model import Work
from . import review
from .literature import paged_discover,citation_graph
from .fulltext import acquire,search_documents
from . import intelligence

STYLE="""*{box-sizing:border-box}body{margin:0;background:#f2f5f8;color:#182b3d;font:15px/1.5 system-ui,sans-serif}
header{background:#18344c;color:white;padding:18px 5%}header a{color:white;text-decoration:none}
main{max-width:1180px;margin:auto;padding:24px}section,article,details{background:white;border:1px solid #d5dee6;border-radius:10px;padding:16px;margin:12px 0}
h1,h2,h3{line-height:1.2}h1{margin:0}h2{font-size:1.35rem}h3{font-size:1.1rem}
a{color:#145c87}label{display:block;margin:8px 0}input,textarea,select,button{font:inherit;border:1px solid #aebdca;border-radius:6px;padding:8px}
input,textarea,select{width:100%;background:#fff;color:#182b3d}textarea{min-height:80px}button{background:#185477;color:white;cursor:pointer;margin-top:8px}
:focus-visible{outline:3px solid #e39726;outline-offset:2px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
small,.muted{color:#506373}pre,blockquote{white-space:pre-wrap;overflow-wrap:anywhere}pre{background:#edf2f6;padding:12px}code{overflow-wrap:anywhere}
nav{display:flex;flex-wrap:wrap;gap:12px}summary{cursor:pointer;font-weight:600}.status{font-weight:600;color:#285d67}
@media(max-width:600px){main{padding:12px}}"""

def e(value):
    return escape(str(value if value is not None else ""),quote=True)

def url(**params):
    return "/?"+urlencode(params)

def link(label,**params):
    return '<a href="'+e(url(**params))+'">'+e(label)+'</a>'

def input_field(name,label,kind="text",value="",required=True):
    return '<label>'+e(label)+'<input name="'+e(name)+'" type="'+e(kind)+'" value="'+e(value)+'"'+(" required" if required else "")+'></label>'

def area(name,label,required=True):
    return '<label>'+e(label)+'<textarea name="'+e(name)+'"'+(" required" if required else "")+'></textarea></label>'

def select(name,label,options):
    return '<label>'+e(label)+'<select name="'+e(name)+'" required>'+''.join('<option value="'+e(v)+'">'+e(k)+'</option>' for v,k in options)+'</select></label>'

def form(token,action,title,fields,**hidden):
    controls={"token":token,"action":action,**hidden}
    return '<form method="post" action="/action">'+''.join('<input type="hidden" name="'+e(k)+'" value="'+e(v)+'">' for k,v in controls.items())+''.join(fields)+'<button type="submit">'+e(title)+'</button></form>'

def details(title,body):
    return '<details><summary>'+e(title)+'</summary>'+body+'</details>'

def report_download(store,p):
    if not store.audit()["ok"]: raise ValueError("Integrity audit failed")
    return json.dumps(store.export(p),ensure_ascii=False,indent=2).encode("utf-8")

def render(store,token,params):
    p=int(params["project"]) if params.get("project") else None
    work=params.get("work")
    doc=params.get("document")
    q=params.get("q","")
    offset=int(params.get("offset","0"))
    if not 0<=offset<=100000: raise ValueError("Invalid page offset")
    body=['<header><h1><a href="/">AetherScholar</a></h1><span>Research studio · local workspace</span></header><main>']
    body.append('<nav><a href="/">Projects and library</a>')
    if p is not None: body.append(link("Project",project=p)+link("Intelligence",project=p,view="intelligence"))
    body.append('</nav>')
    if params.get("notice")=="saved": body.append('<p role="status" class="status">Action saved.</p>')
    if p is None:
        if work or doc: raise ValueError("Select a project first")
        projects=store.rows("SELECT * FROM projects ORDER BY id")
        body.append('<section><h2>Research projects</h2><div class="grid">')
        for project in projects:
            body.append('<article><h3>'+link(project["name"],project=project["id"])+'</h3><p>'+e(project["question"])+'</p></article>')
        body.append('</div>'+details("Create a project",form(token,"project","Create project",[input_field("name","Name"),area("question","Research question"),area("criteria","Inclusion criteria",False)]))+'</section>')
        body.append('<section><h2>Library</h2><form method="get" action="/">'+input_field("q","Search titles, abstracts and authors",value=q,required=False)+'<button>Search</button></form>')
        if projects:
            options=[(x["id"],x["name"]) for x in projects]
            for w in store.search(q,100):
                body.append('<article><h3>'+e(w["title"])+'</h3><p>'+e(w["abstract"][:500])+'</p><small>'+e(w["doi"])+'</small>'+form(token,"candidate","Add to project",[select("project","Project",options)],work=w["id"])+'</article>')
        body.append(details("Add a manual work",form(token,"work","Add work",[input_field("external_id","Local identifier"),input_field("title","Title"),input_field("doi","DOI",required=False),area("abstract","Abstract",False)]))+'</section>')
    else:
        project=store.one("SELECT * FROM projects WHERE id=?",(p,))
        body.append('<section><h2>'+e(project["name"])+'</h2><p>'+e(project["question"])+'</p><small>'+e(project["criteria"])+'</small><p><a href="/export?project='+str(p)+'">Download research JSON</a></p></section>')
        if params.get("view")=="intelligence":
            dossier=intelligence.synthesize(store,p)
            body.append('<section><h2>Research intelligence</h2><p class="muted">Deterministic dossier. Source stances are human annotations, not proof.</p>')
            body.append('<h3>Research plan</h3><ol>'+''.join('<li>'+e(t["objective"])+'</li>' for t in intelligence.plan(store,p)["tasks"])+'</ol>')
            for claim,assessment in zip(dossier["context"]["claims"],dossier["assessments"]):
                body.append('<article><h3>'+e(claim["statement"])+'</h3><p class="status">'+e(assessment["status"])+'</p>')
                body.append('<p>Supporting works: '+str(len(assessment["supporting_works"]))+' · Contradicting works: '+str(len(assessment["contradicting_works"]))+'</p>')
                for ev in claim["evidence"]:
                    body.append('<blockquote>'+e(ev["quote"])+'</blockquote><p>'+e(ev["stance"])+' · '+link(ev["title"],project=p,work=ev["work_id"],document=ev["document_id"])+' · '+e(ev["locator"])+'</p>')
                body.append('</article>')
            body.append('<h3>Retrieve included source passages</h3><form method="get" action="/"><input type="hidden" name="project" value="'+str(p)+'"><input type="hidden" name="view" value="intelligence">'+input_field("q","Research query",value=q)+'<button>Retrieve</button></form>')
            if q:
                hits=intelligence.retrieve(store,p,q)
                body.append('<p>'+e(hits["note"])+'</p>')
                for hit in hits["passages"]:
                    body.append('<article>'+link(hit["title"],project=p,work=hit["work_id"],document=hit["document_id"])+'<blockquote>'+e(hit["quote"])+'</blockquote><small>'+e(hit["locator"])+' · offsets '+str(hit["start"])+'–'+str(hit["end"])+'</small></article>')
            body.append('</section><p>Optional model drafting is available through the explicit local CLI research-run command.</p>')
            return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AetherScholar Intelligence</title><style>'+STYLE+'</style></head>'+''.join(body)+'</main></html>'
        reviewers=store.rows("SELECT name FROM reviewers WHERE project_id=? ORDER BY name",(p,))
        reviewer_options=[(x["name"],x["name"]) for x in reviewers]
        stages=[("abstract","Abstract"),("fulltext","Full text")]
        decisions=[("include","Include"),("exclude","Exclude"),("uncertain","Uncertain")]
        if work:
            w=store.one("""SELECT w.*,c.status,c.reason FROM works w JOIN candidates c ON c.work_id=w.id
                WHERE c.project_id=? AND w.id=?""",(p,work))
            body.append('<section><h2>'+e(w["title"])+'</h2><p>'+e(w["abstract"])+'</p><p class="status">'+e(w["status"])+' — '+e(w["reason"])+'</p>')
            a=review.stage_state(store,p,work,"abstract")
            f=review.stage_state(store,p,work,"fulltext")
            if not a["votes"]:
                body.append(details("Legacy direct screening",form(token,"screen","Record decision",[select("status","Decision",[("pending","Pending"),*decisions[:2]]),area("reason","Reason")],project=p,work=work)))
            for stage in (a,f):
                body.append('<h3>'+e(stage["stage"])+' · '+e(stage["state"])+'</h3>')
                for vote in stage["votes"]:
                    body.append('<p>'+e(vote["reviewer"])+': '+e(vote["decision"])+' — '+e(vote["reason"])+'</p>')
                if stage["adjudication"]: body.append('<p>Adjudicated by '+e(stage["adjudication"]["adjudicator"])+': '+e(stage["adjudication"]["reason"])+'</p>')
            if reviewer_options:
                body.append(details("Review vote",form(token,"vote","Save vote",[select("reviewer","Reviewer label",reviewer_options),select("stage","Stage",stages),select("decision","Decision",decisions),area("reason","Rationale")],project=p,work=work)))
                body.append(details("Adjudicate",form(token,"adjudicate","Adjudicate",[select("adjudicator","Separate adjudicator",reviewer_options),select("stage","Stage",stages),select("decision","Decision",decisions[:2]),area("reason","Rationale")],project=p,work=work)))
            body.append('</section><section><h2>Source documents</h2>')
            docs=store.rows("SELECT id,locator FROM documents WHERE work_id=? ORDER BY locator,id",(work,))
            for d in docs[:200]: body.append('<p>'+link(d["locator"],project=p,work=work,document=d["id"])+'</p>')
            body.append(details("Paste source text",form(token,"document","Store immutable text",[input_field("locator","Source locator (page or section)"),area("content","Exact source text")],project=p,work=work)))
            body.append(details("Acquire licensed Europe PMC full text",form(token,"acquire","Acquire article",[input_field("pmcid","PMCID")],project=p,work=work)))
            if doc:
                d=store.one("SELECT * FROM documents WHERE id=? AND work_id=?",(doc,work))
                body.append('<h3>'+e(d["locator"])+'</h3><pre>'+e(d["content"][:200000])+'</pre>')
                if len(d["content"])>200000: body.append('<p>Display truncated. Use CLI for complete text.</p>')
                claims=store.rows("SELECT id,statement FROM claims WHERE project_id=? ORDER BY id",(p,))
                if claims:
                    body.append(form(token,"quote","Link exact evidence",[select("claim","Claim",[(x["id"],x["statement"]) for x in claims]),area("quote","Unique exact quote"),select("stance","Stance",[(x,x) for x in ("supports","contradicts","context")]),area("note","Note",False)],project=p,work=work,document=doc))
                fields=store.rows("SELECT * FROM extraction_fields WHERE project_id=? ORDER BY name",(p,))
                if fields:
                    body.append(form(token,"extract","Save extraction",[select("field","Field",[(x["name"],x["name"]) for x in fields]),area("value","Human-extracted value"),area("quote","Unique exact source quote")],project=p,work=work,document=doc))
            body.append('</section><section><h2>Bias and extraction history</h2>')
            for x in store.rows("SELECT * FROM extraction_events WHERE project_id=? AND work_id=? ORDER BY id",(p,work)):
                body.append('<article><strong>'+e(x["field"])+'</strong><p>'+e(x["value"])+'</p><blockquote>'+e(x["quote"])+'</blockquote></article>')
            for x in store.rows("SELECT * FROM bias_events WHERE project_id=? AND work_id=? ORDER BY id",(p,work)):
                body.append('<article>'+e(x["domain"])+': '+e(x["judgment"])+' — '+e(x["rationale"])+'</article>')
            body.append(form(token,"bias","Record custom bias judgment",[input_field("domain","Domain"),select("judgment","Judgment",[(x,x) for x in ("low","some concerns","high","unclear")]),area("rationale","Rationale")],project=p,work=work))
            body.append('</section>')
        else:
            body.append('<section><h2>Discovery and reviewers</h2>')
            body.append(form(token,"discover","Search selected provider (network)",[input_field("query","Literature query"),select("provider","Provider",[(x,x) for x in ("crossref","arxiv","openalex","europepmc")])],project=p))
            body.append('<p class="muted">Reviewer labels are self-reported, not authenticated identities.</p><p>'+e(", ".join(x["name"] for x in reviewers))+'</p>'+form(token,"reviewer","Register reviewer label",[input_field("name","Name")],project=p))
            body.append(form(token,"field","Define extraction field",[input_field("name","Field name"),area("description","Definition")],project=p)+'</section>')
            body.append('<section><h2>Review flow</h2><pre>'+e(json.dumps(review.flow(store,p),ensure_ascii=False,indent=2))+'</pre></section>')
            body.append('<section><h2>Candidate queue</h2>')
            candidates=store.rows("""SELECT w.id,w.title,c.status FROM candidates c JOIN works w ON w.id=c.work_id
                WHERE c.project_id=? ORDER BY c.status='pending' DESC,w.title,w.id LIMIT 101 OFFSET ?""",(p,offset))
            for w in candidates[:100]: body.append('<article>'+link(w["title"],project=p,work=w["id"])+' <small>'+e(w["status"])+'</small></article>')
            if offset: body.append(link("Previous page",project=p,offset=max(0,offset-100))+' ')
            if len(candidates)>100: body.append(link("Next page",project=p,offset=offset+100))
            body.append('</section><section><h2>Claims and evidence</h2>'+form(token,"claim","Add claim",[area("statement","Claim statement")],project=p))
            for claim in store.report(p)["claims"]:
                body.append('<article><h3>'+e(claim["statement"])+'</h3><p>'+e(claim["assessment"])+'</p>')
                for ev in claim["evidence"]: body.append('<blockquote>'+e(ev["quote"])+'</blockquote><small>'+e(ev["stance"])+' · '+e(ev["screening_status"])+' · '+e(ev["locator"])+'</small>')
                body.append('</article>')
            body.append('</section><section><h2>Full-text search</h2><form method="get" action="/"><input type="hidden" name="project" value="'+str(p)+'">'+input_field("textq","Search exact stored source text",value=params.get("textq",""))+'<button>Search documents</button></form>')
            if params.get("textq"):
                for d in search_documents(store,params["textq"],20,p):
                    body.append('<article>'+link(d["title"],project=p,work=d["work_id"],document=d["id"])+'<p>'+e(d["excerpt"])+'</p></article>')
            body.append('</section>')
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AetherScholar Studio</title><style>'+STYLE+'</style></head>'+''.join(body)+'</main></html>'

def exact_span(store,work,document,quote):
    text=store.one("SELECT content FROM documents WHERE id=? AND work_id=?",(document,work))["content"]
    start=text.find(quote)
    if not quote.strip() or start<0 or text.find(quote,start+1)>=0: raise ValueError("Quote must match exactly once")
    return start,start+len(quote)

def perform(store,f):
    action=f["action"]
    if action=="project": return url(project=store.project(f["name"],f["question"],f.get("criteria","")),notice="saved")
    if action=="work":
        store.add_work(Work("manual",f["external_id"],f["title"],doi=f.get("doi",""),abstract=f.get("abstract","")))
        return url(notice="saved")
    p=int(f["project"])
    store.one("SELECT id FROM projects WHERE id=?",(p,))
    work=f.get("work")
    if action=="candidate": store.candidate(p,work)
    elif action=="discover":
        results=paged_discover(store,f["query"],[f["provider"]],20,1,p)
        if any(x["status"]!="ok" for x in results): raise ValueError("Provider search failed; failure recorded")
    elif action=="reviewer": review.register(store,p,f["name"])
    elif action=="field": review.define_field(store,p,f["name"],f["description"])
    elif action=="claim": store.claim(p,f["statement"])
    elif action in {"screen","vote","adjudicate","document","acquire","quote","extract","bias"}:
        store.one("SELECT work_id FROM candidates WHERE project_id=? AND work_id=?",(p,work))
        if action=="screen": store.screen(p,work,f["status"],f["reason"])
        elif action=="vote": review.vote(store,p,work,f["reviewer"],f["stage"],f["decision"],f["reason"])
        elif action=="adjudicate": review.adjudicate(store,p,work,f["stage"],f["decision"],f["adjudicator"],f["reason"])
        elif action=="document": store.add_document(work,f["locator"],f["content"])
        elif action=="acquire": acquire(store,work,f["pmcid"])
        elif action=="bias": review.assess_bias(store,p,work,f["domain"],f["judgment"],f["rationale"])
        elif action in {"quote","extract"}:
            d=f["document"]
            start,end=exact_span(store,work,d,f["quote"])
            if action=="quote":
                claim=int(f["claim"])
                store.one("SELECT id FROM claims WHERE id=? AND project_id=?",(claim,p))
                store.link(claim,d,start,end,f["stance"],f.get("note",""))
            else: review.extract(store,p,work,f["field"],f["value"],d,start,end)
    else: raise ValueError("Unknown action")
    params={"project":p,"notice":"saved"}
    if work: params["work"]=work
    if f.get("document"): params["document"]=f["document"]
    return url(**params)

def parse_fields(raw):
    pairs=parse_qs(raw,keep_blank_values=True,strict_parsing=True,max_num_fields=40,encoding="utf-8",errors="strict")
    if any(len(v)!=1 for v in pairs.values()): raise ValueError("Duplicate form field")
    return {k:v[0] for k,v in pairs.items()}

def make_server(path,port=8765):
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def valid_host(self):
            return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
        def reply(self,status,data,ctype="text/html; charset=utf-8",location=None,attachment=False):
            self.send_response(status)
            self.send_header("Content-Type",ctype)
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","no-store")
            self.send_header("Referrer-Policy","no-referrer")
            if location: self.send_header("Location",location)
            if attachment: self.send_header("Content-Disposition",'attachment; filename="research.json"')
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def error(self,status,message):
            self.reply(status,("<!doctype html><meta charset='utf-8'><h1>Research studio</h1><p>"+e(message)+"</p><p><a href='/'>Return to workspace</a></p>").encode())
        def do_GET(self):
            if not self.valid_host(): return self.error(403,"Host rejected")
            u=urlsplit(self.path)
            try:
                params=parse_fields(u.query) if u.query else {}
                with Store(path) as s:
                    if u.path=="/": self.reply(200,render(s,token,params).encode())
                    elif u.path=="/export": self.reply(200,report_download(s,int(params["project"])),"application/json; charset=utf-8",attachment=True)
                    else: self.error(404,"Unknown route")
            except (ValueError,KeyError,TypeError,sqlite3.Error): self.error(400,"Invalid request or unavailable record")
        def do_POST(self):
            if not self.valid_host() or self.headers.get("Origin")!="http://"+self.headers.get("Host",""):
                return self.error(403,"Origin rejected")
            if self.path!="/action": return self.error(404,"Unknown route")
            if self.headers.get_content_type()!="application/x-www-form-urlencoded" or self.headers.get("Transfer-Encoding"):
                return self.error(415,"Unsupported request")
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 1<=length<=2_000_000: return self.error(413,"Request too large")
                self.connection.settimeout(10)
                raw=self.rfile.read(length)
                if len(raw)!=length: raise ValueError("Incomplete request")
                f=parse_fields(raw.decode("utf-8"))
                if not hmac.compare_digest(f.get("token","").encode(),token.encode()): return self.error(403,"Form token rejected")
                with Store(path) as s: location=perform(s,f)
                self.reply(303,b"",location=location)
            except ValueError as exc: self.error(400,str(exc))
            except (KeyError,TypeError,sqlite3.Error,OSError,SyntaxError): self.error(400,"Action failed or invalid input")
    return HTTPServer(("127.0.0.1",port),Handler)

def serve_studio(path,port=8765):
    if not 1024<=port<=65535: raise ValueError("Port must be between 1024 and 65535")
    with Store(path): pass
    with make_server(path,port) as server:
        print(f"AetherScholar studio: http://127.0.0.1:{port}",flush=True)
        server.serve_forever()
