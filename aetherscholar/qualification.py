"""Repeatable local diagnostics, synthetic case study and measured corpus benchmark."""
from __future__ import annotations
import importlib.util
import platform
import sqlite3
import tempfile
import time
from pathlib import Path
from statistics import median
from .store import Store
from .model import Work,canonical,digest
from . import review,intelligence
from .recovery import backup,restore
from .fulltext import search_documents
from .literature import paged_discover

def doctor():
    with Store(":memory:") as s:
        version=s.db.execute("PRAGMA user_version").fetchone()[0]
        s.db.execute("SELECT COUNT(*) FROM work_fts").fetchone()
        s.db.execute("SELECT COUNT(*) FROM document_fts").fetchone()
    return {"ok":True,"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,"platform":platform.platform(),
        "schema":version,"fts5":True,"pdf_available":importlib.util.find_spec("pypdf") is not None,
        "note":"Local core checked. Optional model and network providers not probed."}

def case_study():
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)
        db=path/"case.sqlite"
        with Store(db) as s:
            p=s.project("Synthetic retrieval review","Does method X improve retrieval?","Synthetic records only")
            works=[Work("manual",f"case-{n}",f"Fictional study {n}") for n in range(4)]
            s.record_search(p,"manual","synthetic fixture",4,[(w,{"synthetic":True}) for w in works])
            ids=[s.one("SELECT work_id FROM aliases WHERE alias=?",(f"provider:manual:case-{n}",))["work_id"] for n in range(4)]
            s.record_search(p,"manual","duplicate fixture",1,[(works[0],{"synthetic":True})])
            for name in ("Reviewer A","Reviewer B","Adjudicator"): review.register(s,p,name)
            docs=[]
            for n,w in enumerate(ids[:3]):
                text=("Method X improved retrieval." if n==0 else "Method X did not improve retrieval." if n==1 else "Not relevant to retrieval.")
                docs.append(s.add_document(w,"synthetic page",text))
                for name in ("Reviewer A","Reviewer B"):
                    review.vote(s,p,w,name,"abstract","exclude" if n==2 else "include","Synthetic decision")
                review.adjudicate(s,p,w,"abstract","exclude" if n==2 else "include","Adjudicator","Synthetic adjudication")
                if n<2:
                    for name in ("Reviewer A","Reviewer B"):
                        review.vote(s,p,w,name,"fulltext","include","Synthetic decision")
                    review.adjudicate(s,p,w,"fulltext","include","Adjudicator","Synthetic adjudication")
            c=s.claim(p,"Method X improves retrieval")
            for n,stance in enumerate(("supports","contradicts")):
                text=s.one("SELECT content FROM documents WHERE id=?",(docs[n],))["content"]
                s.link(c,docs[n],0,len(text),stance)
            review.define_field(s,p,"finding","Exact synthetic result")
            review.extract(s,p,ids[0],"finding","Improvement",docs[0],0,len("Method X improved retrieval."))
            review.assess_bias(s,p,ids[0],"Design","unclear","Synthetic example")
            flow=review.flow(s,p)
            dossier=intelligence.synthesize(s,p)
            if flow["identified_records"]!=5 or flow["unique_discovered_works"]!=4 or flow["final_candidate_status"]!={"include":2,"exclude":1,"pending":1}:
                raise AssertionError("Unexpected synthetic flow")
            if dossier["assessments"][0]["status"]!="mixed annotated evidence": raise AssertionError("Contradiction missing")
            before=s.export(p)
            if not s.audit()["ok"]: raise AssertionError("Synthetic library audit failed")
        saved=backup(db,path/"backup.sqlite")
        restore(path/"backup.sqlite",path/"restored.sqlite",saved["sha256"])
        with Store(path/"restored.sqlite") as s:
            if s.export(p)!=before: raise AssertionError("Restored case differs")
            if not s.audit()["ok"]: raise AssertionError("Restored audit failed")
        return {"ok":True,"synthetic":True,"flow":flow,"assessments":dossier["assessments"],
            "restored_export_equal":True,"note":"Fictional reproducibility case, not a real scientific review."}

def benchmark(works=10000,queries=7):
    if type(works) is not int or not 1<=works<=100000 or type(queries) is not int or not 1<=queries<=30:
        raise ValueError("Benchmark works 1–100,000; queries 1–30")
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/"bench.sqlite"
        with Store(path) as s:
            p=s.project("Benchmark","Synthetic retrieval workload")
            start=time.perf_counter()
            for batch in range(0,works,100):
                with s.db:
                    s.db.execute("BEGIN IMMEDIATE")
                    for n in range(batch,min(batch+100,works)):
                        marker="quasarneedle" if n%100==0 else "ordinaryterm"
                        work=Work("manual",f"bench-{n}",f"Document {n}",abstract="Synthetic "+marker)
                        wid,_=s._upsert(work,{"synthetic":True})
                        s._candidate(p,wid)
                        content=f"Document {n}. {marker} "+"repeatable synthetic context "*20
                        sha=digest(content)
                        doc=digest(canonical([wid,"p1",sha]))
                        s.db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)",(doc,wid,"p1",content,sha,"synthetic"))
            ingest_seconds=time.perf_counter()-start
            expected=min(100,(works+99)//100)
            samples=[]
            for _ in range(queries):
                t=time.perf_counter()
                hits=search_documents(s,"quasarneedle",100,p)
                samples.append(time.perf_counter()-t)
                if len(hits)!=expected: raise AssertionError("Unexpected benchmark result count")
                for hit in hits:
                    content=s.one("SELECT content FROM documents WHERE id=?",(hit["id"],))["content"]
                    if "quasarneedle" not in content: raise AssertionError("Unexpected benchmark hit")
            t=time.perf_counter()
            retrieved=intelligence.retrieve(s,p,"quasarneedle",12,"all")
            retrieval_seconds=time.perf_counter()-t
            if len(retrieved["passages"])!=min(12,expected): raise AssertionError("Unexpected passage count")
            t=time.perf_counter()
            audit=s.audit()
            audit_seconds=time.perf_counter()-t
            if not audit["ok"]: raise AssertionError("Benchmark audit failed")
            s.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            size=path.stat().st_size
        t=time.perf_counter()
        backup(path,Path(temp)/"snapshot.sqlite")
        backup_seconds=time.perf_counter()-t
    return {"ok":True,"synthetic":True,"works":works,"documents":works,"query_samples":queries,
        "expected_hits":expected,"ingest_seconds":ingest_seconds,"median_fts_seconds":median(samples),
        "max_fts_seconds":max(samples),"retrieval_with_audit_seconds":retrieval_seconds,"audit_seconds":audit_seconds,
        "backup_seconds":backup_seconds,"database_bytes":size,"environment":doctor(),
        "note":"Measured on this machine; not a claim of real-corpus recall, Raspberry Pi speed or comparative superiority."}

def live_smoke(providers=None,transport=None):
    """Explicit network probe with fixed public query, no user's library content."""
    providers=providers or ["crossref","arxiv","openalex","europepmc"]
    with Store(":memory:") as s:
        kwargs={"transport":transport} if transport is not None else {}
        results=paged_discover(s,"machine learning",providers,2,1,**kwargs)
        ok=all(x["status"]=="ok" and x["count"]>0 for x in results) and s.audit()["ok"]
    return {"ok":ok,"results":results,"note":"Point-in-time public metadata smoke only, not full API or license validation."}
