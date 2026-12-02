"""Deterministic scholarly retrieval and evidence synthesis; no semantic proof claims."""
from __future__ import annotations
import re
import json
from contextlib import contextmanager
from .model import canonical,digest

STOP=frozenset("a an and are as at be by for from how in is it of on or that the to was were what when where which who why with does do did can could should would".split())

def terms(text):
    return [t.casefold() for t in re.findall(r"[^\W_]+",text,flags=re.UNICODE) if t.casefold() not in STOP]

def bounded_query(query):
    if not isinstance(query,str) or not query.strip() or len(query)>2000:
        raise ValueError("Query must have 1–2000 characters")
    tokens=list(dict.fromkeys(terms(query)))
    if not 1<=len(tokens)<=32: raise ValueError("Use 1–32 distinct informative search terms")
    return tokens

def plan(store,project):
    """Deterministic scaffold, not AI-inferred hypotheses or factual findings."""
    p=store.one("SELECT * FROM projects WHERE id=?",(project,))
    query=" ".join(dict.fromkeys(terms(p["question"])))[:2000]
    report=store.report(project)
    return {"project_id":project,"question":p["question"],"criteria":p["criteria"],
        "proposed_query":query,"tasks":[
            {"id":"P1","objective":"Define population, concepts, comparison and outcomes where applicable","depends_on":[]},
            {"id":"P2","objective":"Review search terms and run explicit provider searches","depends_on":["P1"]},
            {"id":"P3","objective":"Screen candidates and record inclusion/exclusion rationales","depends_on":["P2"]},
            {"id":"P4","objective":"Acquire permitted source text and extract exact evidence","depends_on":["P3"]},
            {"id":"P5","objective":"Compare supportive and contradictory findings; assess bias","depends_on":["P4"]},
            {"id":"P6","objective":"Review synthesis and unresolved gaps before publication","depends_on":["P5"]}],
        "hypotheses":[{"claim_id":c["id"],"statement":c["statement"],"status":"user-authored claim; not established"} for c in report["claims"]],
        "observations":{"candidate_counts":report["counts"],"search_runs":len(report["searches"]),"claims":len(report["claims"])},
        "note":"Planning scaffold only; no automatic searches, votes or invented scientific hypotheses."}

def checked(store):
    if not store.audit()["ok"]: raise ValueError("Integrity audit failed")

@contextmanager
def read_snapshot(store):
    """Keep audit and reads on one SQLite snapshot, without holding it during model calls."""
    owned=not store.db.in_transaction
    if owned: store.db.execute("BEGIN")
    try:
        yield
    finally:
        if owned: store.db.rollback()

def retrieve(store,project,query,limit=12,scope="include"):
    with read_snapshot(store):
        return _retrieve(store,project,query,limit,scope)

def _retrieve(store,project,query,limit,scope):
    """Fuse document BM25 and title/abstract rank, rerank exact Unicode passages."""
    if type(limit) is not int or not 1<=limit<=50 or scope not in {"include","pending","all"}:
        raise ValueError("Invalid retrieval scope or limit")
    tokens=bounded_query(query)
    store.one("SELECT id FROM projects WHERE id=?",(project,))
    checked(store)
    expression=" OR ".join('"'+t+'"' for t in tokens)
    where="" if scope=="all" else " AND c.status=?"
    params=(project,expression) if scope=="all" else (project,expression,scope)
    doc_hits=store.rows("""SELECT d.id,d.work_id FROM document_fts JOIN documents d ON d.rowid=document_fts.rowid
        JOIN candidates c ON c.work_id=d.work_id AND c.project_id=?
        WHERE document_fts MATCH ?"""+where+" ORDER BY bm25(document_fts),d.id LIMIT 80",params)
    meta_hits=store.rows("""SELECT w.id FROM work_fts JOIN works w ON w.rowid=work_fts.rowid
        JOIN candidates c ON c.work_id=w.id AND c.project_id=?
        WHERE work_fts MATCH ?"""+where+" ORDER BY bm25(work_fts),w.id LIMIT 40",params)
    meta_rank={row["id"]:i for i,row in enumerate(meta_hits,1)}
    doc_rank={row["id"]:i for i,row in enumerate(doc_hits,1)}
    result=[]
    wanted=set(tokens)
    # Bound passage scanning to the first 200k code points in each selected
    # document; explicitly disclose truncation instead of implying exhaustive recall.
    truncated=0
    for hit in doc_hits:
        d=store.one("""SELECT d.id,d.work_id,d.locator,d.sha256,d.content,w.title,w.doi,c.status FROM documents d JOIN works w ON w.id=d.work_id
            JOIN candidates c ON c.work_id=d.work_id AND c.project_id=? WHERE d.id=?""",(project,hit["id"]))
        truncated+=int(len(d["content"])>200000)
        text=d["content"][:200000]
        spans=[]
        # Overlap windows to avoid losing boundary-spanning phrases.
        for start in range(0,len(text),600):
            end=min(start+900,len(text))
            quote=text[start:end]
            coverage=len(wanted.intersection(terms(quote)))
            if coverage:
                spans.append((coverage,start,end,quote))
            if end==len(text): break
        for coverage,start,end,quote in sorted(spans,key=lambda x:(-x[0],x[1]))[:2]:
            score=coverage/len(wanted)+1/(60+doc_rank[d["id"]])
            if d["work_id"] in meta_rank: score+=1/(60+meta_rank[d["work_id"]])
            result.append({"document_id":d["id"],"work_id":d["work_id"],"title":d["title"],"doi":d["doi"],
                "locator":d["locator"],"sha256":d["sha256"],"status":d["status"],
                "start":start,"end":end,"quote":quote,"score":round(score,10)})
    result.sort(key=lambda x:(-x["score"],x["document_id"],x["start"]))
    return {"project_id":project,"query":query,"scope":scope,"passages":result[:limit],
        "documents_considered":len(doc_hits),"truncated_documents":truncated,
        "note":"Lexical BM25 plus term coverage and metadata rank; bounded retrieval, not embeddings or exhaustive recall. Passages are unlinked candidates, not evidence."}

def evidence_context(store,project):
    """Return canonical claim-scoped eligible evidence, including opposing stances."""
    with read_snapshot(store):
        return _evidence_context(store,project)

def _evidence_context(store,project):
    checked(store)
    report=store.report(project)
    claims=[]
    for c in report["claims"]:
        evidence=[]
        for item in c["evidence"]:
            if item["screening_status"]!="include": continue
            evidence.append({k:item[k] for k in ("id","document_id","work_id","title","doi","locator","sha256","start","end","quote","stance","note")})
        claims.append({"id":c["id"],"statement":c["statement"],"evidence":evidence})
    return {"project_id":project,"question":report["project"]["question"],"criteria":report["project"]["criteria"],"claims":claims}

def classify(claim):
    sides={s:sorted({e["work_id"] for e in claim["evidence"] if e["stance"]==s}) for s in ("supports","contradicts","context")}
    if sides["supports"] and sides["contradicts"]: status="mixed annotated evidence"
    elif sides["supports"]: status="support annotated; truth unverified"
    elif sides["contradicts"]: status="contradiction annotated; truth unverified"
    else: status="no directional included evidence"
    return {"claim_id":claim["id"],"statement":claim["statement"],"status":status,
            "supporting_works":sides["supports"],"contradicting_works":sides["contradicts"],
            "context_works":sides["context"],"overlap":sorted(set(sides["supports"])&set(sides["contradicts"])),
            "evidence_ids":[e["id"] for e in claim["evidence"]],
            "note":"Counts unique work IDs, not independent trials. Stances are human annotations, not algorithmic entailment."}

def synthesize(store,project):
    context=evidence_context(store,project)
    return {"schema":1,"context":context,"context_sha256":digest(canonical(context)),
        "assessments":[classify(c) for c in context["claims"]],
        "status":"deterministic evidence dossier; human interpretation required"}

def validate_draft(value,context):
    """Require one draft item per cited claim and complete its opposing evidence.
    Citation integrity is structural; wording remains unverified."""
    if not isinstance(value,dict) or set(value)!={"items"} or not isinstance(value["items"],list) or len(value["items"])>40:
        raise ValueError("Invalid draft structure")
    claims={c["id"]:c for c in context["claims"]}
    seen=set()
    items=[]
    for item in value["items"]:
        if not isinstance(item,dict) or set(item)!={"claim_id","statement","evidence_ids"}:
            raise ValueError("Invalid draft item")
        cid=item["claim_id"]
        if type(cid) is not int or cid not in claims or cid in seen:
            raise ValueError("Unknown or duplicate claim ID")
        seen.add(cid)
        statement=item["statement"]
        ids=item["evidence_ids"]
        allowed={e["id"] for e in claims[cid]["evidence"]}
        opposing={e["id"] for e in claims[cid]["evidence"] if e["stance"]=="contradicts"}
        if not isinstance(statement,str) or not statement.strip() or len(statement)>4000:
            raise ValueError("Invalid statement")
        if not isinstance(ids,list) or not ids or any(type(i) is not int or i not in allowed for i in ids) or len(set(ids))!=len(ids):
            raise ValueError("Invalid or cross-claim evidence ID")
        if not opposing.issubset(ids):
            raise ValueError("Draft omits annotated contradictory evidence")
        items.append({"claim_id":cid,"statement":statement,"evidence_ids":sorted(ids)})
    return {"items":items}

def validate_critique(value,draft):
    if not isinstance(value,dict) or set(value)!={"issues"} or not isinstance(value["issues"],list) or len(value["issues"])>100:
        raise ValueError("Invalid critique")
    claims={x["claim_id"] for x in draft["items"]}
    for issue in value["issues"]:
        if not isinstance(issue,dict) or set(issue)!={"claim_id","concern"} or type(issue["claim_id"]) is not int or issue["claim_id"] not in claims:
            raise ValueError("Critic cited an unknown claim")
        if not isinstance(issue["concern"],str) or not issue["concern"].strip() or len(issue["concern"])>4000:
            raise ValueError("Invalid concern")
    return value

def audit_bundle(store,project,bundle):
    """Validate saved draft against exact current eligible context; never approve truth."""
    current=evidence_context(store,project)
    keys={"schema","project_id","context_sha256","context","draft_model","critic_model","draft","critic","status","prompt_version","draft_prompt_sha256","critic_prompt_sha256","bundle_sha256"}
    if not isinstance(bundle,dict) or set(bundle)!=keys or type(bundle["schema"]) is not int or bundle["schema"]!=1 or type(bundle["project_id"]) is not int or bundle["project_id"]!=project:
        raise ValueError("Invalid bundle schema or project")
    from .orchestration import DRAFT_PROMPT,CRITIC_PROMPT,model_name
    model_name(bundle["draft_model"])
    if bundle["critic_model"] is not None: model_name(bundle["critic_model"])
    if type(bundle["prompt_version"]) is not int or bundle["prompt_version"]!=1 or bundle["draft_prompt_sha256"]!=digest(DRAFT_PROMPT) or bundle["critic_prompt_sha256"]!=digest(CRITIC_PROMPT):
        raise ValueError("Unknown prompt contract")
    if bundle["status"]!="unverified model draft; human review required":
        raise ValueError("Invalid draft status")
    if bundle["context_sha256"]!=digest(canonical(current)) or canonical(bundle["context"])!=canonical(current):
        raise ValueError("Stale or mismatched evidence context")
    draft=validate_draft(bundle["draft"],current)
    if bundle["critic_model"] is not None and draft["items"]:
        validate_critique(bundle["critic"],draft)
    elif bundle["critic"] is not None:
        raise ValueError("Unexpected critique")
    if bundle.get("bundle_sha256")!=digest(canonical({k:v for k,v in bundle.items() if k!="bundle_sha256"})):
        raise ValueError("Bundle digest mismatch")
    return {"ok":True,"status":"citation structure and current context verified; semantic validity unverified",
        "claim_count":len(draft["items"])}
