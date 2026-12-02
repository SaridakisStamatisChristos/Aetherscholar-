"""One command-line entrypoint for the local research lifecycle."""
from __future__ import annotations
import argparse
import json
import sqlite3
import sys
from pathlib import Path
from .store import Store
from .model import Work
from .providers import discover
from .exports import import_works,read_document,bibtex,ris
from .assistant import suggest,evidence_packet
from .dashboard import serve
from .literature import paged_discover,citation_graph
from .fulltext import acquire,search_documents
from . import review
from .studio import serve_studio
from . import intelligence
from .orchestration import research_run
from . import recovery,corpus,qualification

def parser():
    p=argparse.ArgumentParser(prog="aetherscholar",description="Local scholarly research and evidence workspace")
    p.add_argument("--db",default="aetherscholar.sqlite",help="Local database path")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("init")
    a=sub.add_parser("project"); a.add_argument("name"); a.add_argument("question"); a.add_argument("--criteria",default="")
    a=sub.add_parser("add"); a.add_argument("external_id"); a.add_argument("title"); a.add_argument("--doi",default=""); a.add_argument("--arxiv",default=""); a.add_argument("--author",action="append",default=[]); a.add_argument("--year",type=int); a.add_argument("--abstract",default="")
    a=sub.add_parser("import"); a.add_argument("file"); a.add_argument("--project",type=int)
    a=sub.add_parser("discover"); a.add_argument("query"); a.add_argument("--provider",action="append",choices=["crossref","arxiv","openalex"]); a.add_argument("--limit",type=int,default=20); a.add_argument("--project",type=int)
    a=sub.add_parser("discover-pages"); a.add_argument("query"); a.add_argument("--provider",action="append",choices=["crossref","arxiv","openalex","europepmc"]); a.add_argument("--page-size",type=int,default=20); a.add_argument("--pages",type=int,default=3); a.add_argument("--project",type=int)
    a=sub.add_parser("acquire"); a.add_argument("work"); a.add_argument("pmcid")
    a=sub.add_parser("search-text"); a.add_argument("query"); a.add_argument("--limit",type=int,default=20); a.add_argument("--project",type=int)
    a=sub.add_parser("graph"); a.add_argument("--project",type=int)
    a=sub.add_parser("search"); a.add_argument("query",nargs="?",default=""); a.add_argument("--limit",type=int,default=50)
    a=sub.add_parser("candidate"); a.add_argument("project",type=int); a.add_argument("work")
    a=sub.add_parser("screen"); a.add_argument("project",type=int); a.add_argument("work"); a.add_argument("status",choices=["pending","include","exclude"]); a.add_argument("reason")
    a=sub.add_parser("document"); a.add_argument("work"); a.add_argument("file")
    a=sub.add_parser("documents"); a.add_argument("work")
    a=sub.add_parser("text"); a.add_argument("document")
    a=sub.add_parser("claim"); a.add_argument("project",type=int); a.add_argument("statement")
    a=sub.add_parser("evidence"); a.add_argument("claim",type=int); a.add_argument("document"); a.add_argument("start",type=int); a.add_argument("end",type=int); a.add_argument("stance",choices=["supports","contradicts","context"]); a.add_argument("--note",default="")
    a=sub.add_parser("quote"); a.add_argument("claim",type=int); a.add_argument("document"); a.add_argument("quote"); a.add_argument("stance",choices=["supports","contradicts","context"]); a.add_argument("--note",default="")
    a=sub.add_parser("report"); a.add_argument("project",type=int)
    a=sub.add_parser("export"); a.add_argument("project",type=int); a.add_argument("file"); a.add_argument("--format",choices=["json","bibtex","ris"],default="json")
    a=sub.add_parser("packet"); a.add_argument("project",type=int)
    a=sub.add_parser("suggest"); a.add_argument("project",type=int); a.add_argument("--model",required=True)
    a=sub.add_parser("reviewer"); a.add_argument("project",type=int); a.add_argument("name")
    a=sub.add_parser("vote"); a.add_argument("project",type=int); a.add_argument("work"); a.add_argument("reviewer"); a.add_argument("stage",choices=["abstract","fulltext"]); a.add_argument("decision",choices=["include","exclude","uncertain"]); a.add_argument("reason")
    a=sub.add_parser("adjudicate"); a.add_argument("project",type=int); a.add_argument("work"); a.add_argument("stage",choices=["abstract","fulltext"]); a.add_argument("decision",choices=["include","exclude"]); a.add_argument("adjudicator"); a.add_argument("reason")
    a=sub.add_parser("flow"); a.add_argument("project",type=int)
    a=sub.add_parser("field"); a.add_argument("project",type=int); a.add_argument("name"); a.add_argument("description")
    a=sub.add_parser("extract"); a.add_argument("project",type=int); a.add_argument("work"); a.add_argument("field"); a.add_argument("value"); a.add_argument("document"); a.add_argument("start",type=int); a.add_argument("end",type=int)
    a=sub.add_parser("bias"); a.add_argument("project",type=int); a.add_argument("work"); a.add_argument("domain"); a.add_argument("judgment",choices=["low","some concerns","high","unclear"]); a.add_argument("rationale")
    a=sub.add_parser("studio"); a.add_argument("--port",type=int,default=8765)
    a=sub.add_parser("plan"); a.add_argument("project",type=int)
    a=sub.add_parser("retrieve"); a.add_argument("project",type=int); a.add_argument("query"); a.add_argument("--limit",type=int,default=12); a.add_argument("--scope",choices=["include","pending","all"],default="include")
    a=sub.add_parser("synthesize"); a.add_argument("project",type=int)
    a=sub.add_parser("research-run"); a.add_argument("project",type=int); a.add_argument("--model",required=True); a.add_argument("--critic"); a.add_argument("--output")
    a=sub.add_parser("validate-draft"); a.add_argument("project",type=int); a.add_argument("file")
    a=sub.add_parser("backup"); a.add_argument("destination")
    a=sub.add_parser("restore"); a.add_argument("source"); a.add_argument("destination"); a.add_argument("--sha256")
    a=sub.add_parser("ingest-directory"); a.add_argument("directory"); a.add_argument("--project",type=int); a.add_argument("--max-files",type=int,default=10000)
    sub.add_parser("doctor")
    sub.add_parser("case-study")
    a=sub.add_parser("benchmark"); a.add_argument("--works",type=int,default=10000); a.add_argument("--queries",type=int,default=7)
    a=sub.add_parser("live-smoke"); a.add_argument("--provider",action="append",choices=["crossref","arxiv","openalex","europepmc"])
    sub.add_parser("audit")
    a=sub.add_parser("serve"); a.add_argument("--port",type=int,default=8765)
    return p

def output(value):
    print(json.dumps(value,ensure_ascii=True,indent=2))

def run(s,a):
    c=a.command
    if c=="init": return {"initialized":True}
    if c=="project": return {"project_id":s.project(a.name,a.question,a.criteria)}
    if c=="add": return {"work_id":s.add_work(Work("manual",a.external_id,a.title,a.author,a.year,a.doi,a.arxiv,a.abstract))}
    if c=="import": return {"work_ids":import_works(s,a.file,a.project)}
    if c=="discover": return discover(s,a.query,a.provider or ["crossref"],a.limit,a.project)
    if c=="discover-pages": return paged_discover(s,a.query,a.provider or ["crossref"],a.page_size,a.pages,a.project)
    if c=="acquire": return acquire(s,a.work,a.pmcid)
    if c=="search-text": return search_documents(s,a.query,a.limit,a.project)
    if c=="graph": return citation_graph(s,a.project)
    if c=="search": return s.search(a.query,a.limit)
    if c=="candidate": s.candidate(a.project,a.work); return {"assigned":True}
    if c=="screen": s.screen(a.project,a.work,a.status,a.reason); return {"screened":True}
    if c=="document": return {"document_ids":s.add_documents(a.work,read_document(a.file))}
    if c=="documents": return s.rows("SELECT id,locator,sha256,added_at FROM documents WHERE work_id=? ORDER BY id",(a.work,))
    if c=="text": return s.one("SELECT id,locator,content FROM documents WHERE id=?",(a.document,))
    if c=="claim": return {"claim_id":s.claim(a.project,a.statement)}
    if c=="evidence": return {"evidence_id":s.link(a.claim,a.document,a.start,a.end,a.stance,a.note)}
    if c=="quote":
        content=s.one("SELECT content FROM documents WHERE id=?",(a.document,))["content"]
        start=content.find(a.quote)
        if not a.quote.strip() or start<0 or content.find(a.quote,start+1)>=0:
            raise ValueError("Quote must match exactly once; use explicit offsets for repeated text")
        return {"evidence_id":s.link(a.claim,a.document,start,start+len(a.quote),a.stance,a.note)}
    if c=="report": return s.report(a.project)
    if c=="reviewer": return {"reviewer":review.register(s,a.project,a.name)}
    if c=="vote": return {"vote_id":review.vote(s,a.project,a.work,a.reviewer,a.stage,a.decision,a.reason)}
    if c=="adjudicate": return {"adjudication_id":review.adjudicate(s,a.project,a.work,a.stage,a.decision,a.adjudicator,a.reason)}
    if c=="flow": return review.flow(s,a.project)
    if c=="field": review.define_field(s,a.project,a.name,a.description); return {"defined":True}
    if c=="extract": return {"extraction_id":review.extract(s,a.project,a.work,a.field,a.value,a.document,a.start,a.end)}
    if c=="bias": return {"bias_id":review.assess_bias(s,a.project,a.work,a.domain,a.judgment,a.rationale)}
    if c=="plan": return intelligence.plan(s,a.project)
    if c=="retrieve": return intelligence.retrieve(s,a.project,a.query,a.limit,a.scope)
    if c=="synthesize": return intelligence.synthesize(s,a.project)
    if c=="research-run":
        result=research_run(s,a.project,a.model,a.critic)
        if a.output:
            with Path(a.output).open("x",encoding="utf-8",newline="\n") as f: json.dump(result,f,ensure_ascii=False,indent=2)
        return result
    if c=="validate-draft":
        with Path(a.file).open("rb") as f: data=f.read(4_000_001)
        if len(data)>4_000_000: raise ValueError("Bundle too large")
        return intelligence.audit_bundle(s,a.project,json.loads(data))
    if c=="ingest-directory": return corpus.ingest(s,a.directory,a.project,a.max_files)
    if c=="audit": return s.audit()
    if c=="packet": return evidence_packet(s,a.project)
    if c=="suggest": return suggest(s,a.project,a.model)
    if c=="export":
        if not s.audit()["ok"]: raise ValueError("Integrity audit failed")
        data=s.export(a.project)
        if a.format=="json": text=json.dumps(data,ensure_ascii=False,indent=2)+"\n"
        elif a.format=="bibtex": text=bibtex(data["works"])
        else: text=ris(data["works"])
        # Exclusive create prevents accidental overwrite of library/database files.
        with Path(a.file).open("x",encoding="utf-8",newline="\n") as f: f.write(text)
        return {"exported":a.file,"format":a.format}
    raise ValueError("Unknown command")

def main(argv=None):
    a=parser().parse_args(argv)
    try:
        # Diagnostics and recovery never create or migrate the default database.
        if a.command in {"backup","restore","doctor","benchmark","case-study","live-smoke"}:
            if a.command=="backup": value=recovery.backup(a.db,a.destination)
            elif a.command=="restore": value=recovery.restore(a.source,a.destination,a.sha256)
            elif a.command=="doctor": value=qualification.doctor()
            elif a.command=="benchmark": value=qualification.benchmark(a.works,a.queries)
            elif a.command=="case-study": value=qualification.case_study()
            else: value=qualification.live_smoke(a.provider)
            output(value)
            return 0 if value.get("ok",True) else 1
        if a.command=="studio":
            serve_studio(a.db,a.port)
            return 0
        if a.command=="serve":
            serve(a.db,a.port)
            return 0
        with Store(a.db) as s:
            value=run(s,a)
        output(value)
        if a.command=="audit" and not value["ok"]: return 1
        if a.command=="ingest-directory" and value["failed"]: return 1
        if a.command in {"discover","discover-pages"} and any(v["status"]!="ok" for v in value): return 1
        return 0
    except (ValueError,OSError,sqlite3.Error,KeyError,TypeError,SyntaxError,AssertionError) as exc:
        print(f"Error: {exc}",file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
