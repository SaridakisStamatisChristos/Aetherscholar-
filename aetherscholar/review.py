"""Explicit human review decisions, structured extraction, and traceable flow metrics."""
from __future__ import annotations
import json
import re
from collections import Counter
from .store import now
from .model import canonical,digest

MIGRATION_3 = """
CREATE TABLE reviewers(
 project_id INTEGER NOT NULL REFERENCES projects(id), name TEXT NOT NULL,
 PRIMARY KEY(project_id,name)
);
CREATE TABLE review_votes(
 id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, work_id TEXT NOT NULL,
 reviewer TEXT NOT NULL, stage TEXT NOT NULL CHECK(stage IN ('abstract','fulltext')),
 decision TEXT NOT NULL CHECK(decision IN ('include','exclude','uncertain')),
 reason TEXT NOT NULL, at TEXT NOT NULL, parent_adjudication INTEGER REFERENCES adjudications(id),
 FOREIGN KEY(project_id,work_id) REFERENCES candidates(project_id,work_id),
 FOREIGN KEY(project_id,reviewer) REFERENCES reviewers(project_id,name)
);
CREATE INDEX review_lookup ON review_votes(project_id,work_id,stage,reviewer,id);
CREATE TABLE adjudications(
 id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, work_id TEXT NOT NULL,
 stage TEXT NOT NULL CHECK(stage IN ('abstract','fulltext')),
 decision TEXT NOT NULL CHECK(decision IN ('include','exclude')),
 adjudicator TEXT NOT NULL, reason TEXT NOT NULL, vote_ids TEXT NOT NULL, at TEXT NOT NULL, parent_adjudication INTEGER REFERENCES adjudications(id),
 FOREIGN KEY(project_id,work_id) REFERENCES candidates(project_id,work_id),
 FOREIGN KEY(project_id,adjudicator) REFERENCES reviewers(project_id,name)
);
CREATE INDEX adjudication_lookup ON adjudications(project_id,work_id,stage,id);
CREATE TABLE extraction_fields(
 project_id INTEGER NOT NULL REFERENCES projects(id), name TEXT NOT NULL,
 description TEXT NOT NULL, PRIMARY KEY(project_id,name)
);
CREATE TABLE extraction_events(
 id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, work_id TEXT NOT NULL,
 field TEXT NOT NULL, value TEXT NOT NULL, document_id TEXT NOT NULL REFERENCES documents(id),
 start INTEGER NOT NULL, end INTEGER NOT NULL, quote TEXT NOT NULL, at TEXT NOT NULL,
 FOREIGN KEY(project_id,work_id) REFERENCES candidates(project_id,work_id),
 FOREIGN KEY(project_id,field) REFERENCES extraction_fields(project_id,name),
 CHECK(start>=0 AND end>start)
);
CREATE TABLE bias_events(
 id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, work_id TEXT NOT NULL,
 domain TEXT NOT NULL, judgment TEXT NOT NULL CHECK(judgment IN ('low','some concerns','high','unclear')),
 rationale TEXT NOT NULL, at TEXT NOT NULL,
 FOREIGN KEY(project_id,work_id) REFERENCES candidates(project_id,work_id)
);
"""

def bounded(value,label,maxlen=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>maxlen:
        raise ValueError(f"{label} must contain 1–{maxlen} characters")
    return value.strip()

def register(store,project,name):
    name=bounded(name,"Reviewer",120)
    with store.db:
        store.db.execute("INSERT OR IGNORE INTO reviewers VALUES(?,?)",(project,name))
    return name

def latest_votes(store,project,work,stage):
    parent=None
    if stage=="fulltext":
        a=stage_state(store,project,work,"abstract")
        if a["state"]!="include": return []
        parent=a["adjudication"]["id"]
    return store.rows("""SELECT v.* FROM review_votes v WHERE project_id=? AND work_id=? AND stage=? AND parent_adjudication IS ?
        AND id=(SELECT MAX(n.id) FROM review_votes n WHERE n.project_id=v.project_id AND n.work_id=v.work_id
        AND n.stage=v.stage AND n.reviewer=v.reviewer AND n.parent_adjudication IS v.parent_adjudication) ORDER BY reviewer""",(project,work,stage,parent))

def stage_state(store,project,work,stage):
    if stage not in {"abstract","fulltext"}: raise ValueError("Invalid review stage")
    votes=latest_votes(store,project,work,stage)
    ids=sorted(v["id"] for v in votes)
    final=store.rows("SELECT * FROM adjudications WHERE project_id=? AND work_id=? AND stage=? ORDER BY id DESC LIMIT 1",(project,work,stage))
    current=final[0] if final and len(ids)>=2 and json.loads(final[0]["vote_ids"])==ids else None
    if current: state=current["decision"]
    elif len(votes)<2: state="awaiting reviewers"
    elif len({v["decision"] for v in votes})!=1 or votes[0]["decision"]=="uncertain": state="conflict"
    else: state="awaiting adjudication"
    return {"stage":stage,"state":state,"votes":votes,"adjudication":current}

def vote(store,project,work,reviewer,stage,decision,reason):
    if stage not in {"abstract","fulltext"} or decision not in {"include","exclude","uncertain"}:
        raise ValueError("Invalid vote")
    reason=bounded(reason,"Vote reason")
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        if stage=="fulltext" and stage_state(store,project,work,"abstract")["state"]!="include":
            raise ValueError("Abstract stage must be adjudicated include first")
        if stage=="fulltext" and not store.rows("SELECT id FROM documents WHERE work_id=? LIMIT 1",(work,)):
            raise ValueError("Full-text stage requires stored source text")
        parent=stage_state(store,project,work,"abstract")["adjudication"]["id"] if stage=="fulltext" else None
        result=store.db.execute("INSERT INTO review_votes(project_id,work_id,reviewer,stage,decision,reason,at,parent_adjudication) VALUES(?,?,?,?,?,?,?,?)",
            (project,work,reviewer,stage,decision,reason,now(),parent)).lastrowid
        # A vote revision invalidates prior adjudication, and thus final eligibility.
        _sync(store,project,work)
        return result

def _sync(store,project,work):
    abstract=stage_state(store,project,work,"abstract")
    fulltext=stage_state(store,project,work,"fulltext")
    if abstract["state"]=="exclude": status,reason="exclude",abstract["adjudication"]["reason"]
    elif abstract["state"]=="include" and fulltext["state"] in {"include","exclude"}:
        status,reason=fulltext["state"],fulltext["adjudication"]["reason"]
    else: status,reason="pending","Structured review incomplete or revised"
    old=store.one("SELECT status,reason FROM candidates WHERE project_id=? AND work_id=?",(project,work))
    if (old["status"],old["reason"])!=(status,reason):
        store.db.execute("UPDATE candidates SET status=?,reason=? WHERE project_id=? AND work_id=?",(status,reason,project,work))
        store.db.execute("INSERT INTO screening_events(project_id,work_id,status,reason,at) VALUES(?,?,?,?,?)",(project,work,status,reason,now()))

def adjudicate(store,project,work,stage,decision,adjudicator,reason):
    if stage not in {"abstract","fulltext"} or decision not in {"include","exclude"}:
        raise ValueError("Invalid adjudication")
    reason=bounded(reason,"Adjudication rationale")
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        if stage=="fulltext" and stage_state(store,project,work,"abstract")["state"]!="include":
            raise ValueError("Abstract stage not included")
        votes=latest_votes(store,project,work,stage)
        if len(votes)<2 or adjudicator in {v["reviewer"] for v in votes}:
            raise ValueError("Two distinct reviewers and a separate adjudicator are required")
        current=stage_state(store,project,work,stage)["adjudication"]
        if current and (current["decision"],current["adjudicator"],current["reason"])==(decision,adjudicator,reason):
            return current["id"]
        parent=stage_state(store,project,work,"abstract")["adjudication"]["id"] if stage=="fulltext" else None
        result=store.db.execute("INSERT INTO adjudications(project_id,work_id,stage,decision,adjudicator,reason,vote_ids,at,parent_adjudication) VALUES(?,?,?,?,?,?,?,?,?)",
            (project,work,stage,decision,adjudicator,reason,canonical(sorted(v["id"] for v in votes)),now(),parent)).lastrowid
        _sync(store,project,work)
        return result

def define_field(store,project,name,description):
    name=bounded(name,"Field name",120)
    description=bounded(description,"Field description")
    with store.db:
        store.db.execute("INSERT INTO extraction_fields VALUES(?,?,?)",(project,name,description))

def extract(store,project,work,field,value,document,start,end):
    value=bounded(value,"Extracted value",8000)
    with store.db:
        d=store.one("""SELECT d.* FROM documents d JOIN candidates c ON c.work_id=d.work_id
            WHERE d.id=? AND d.work_id=? AND c.project_id=?""",(document,work,project))
        if digest(d["content"])!=d["sha256"] or not 0<=start<end<=len(d["content"]) or not d["content"][start:end].strip():
            raise ValueError("Invalid source span")
        return store.db.execute("INSERT INTO extraction_events(project_id,work_id,field,value,document_id,start,end,quote,at) VALUES(?,?,?,?,?,?,?,?,?)",
            (project,work,field,value,document,start,end,d["content"][start:end],now())).lastrowid

def assess_bias(store,project,work,domain,judgment,rationale):
    domain=bounded(domain,"Bias domain",120)
    rationale=bounded(rationale,"Rationale",8000)
    if judgment not in {"low","some concerns","high","unclear"}: raise ValueError("Invalid judgment")
    with store.db:
        return store.db.execute("INSERT INTO bias_events(project_id,work_id,domain,judgment,rationale,at) VALUES(?,?,?,?,?,?)",
            (project,work,domain,judgment,rationale,now())).lastrowid

def flow(store,project):
    store.one("SELECT id FROM projects WHERE id=?",(project,))
    rows=store.rows("""SELECT r.work_id,s.provider FROM search_results r JOIN searches s ON s.id=r.search_id
        WHERE s.project_id=? AND s.status='ok'""",(project,))
    discovered={r["work_id"] for r in rows}
    candidates=store.rows("SELECT work_id,status,reason FROM candidates WHERE project_id=? ORDER BY work_id",(project,))
    abstract=Counter()
    fulltext=Counter()
    reasons=Counter()
    legacy=Counter()
    for c in candidates:
        a=stage_state(store,project,c["work_id"],"abstract")
        f=stage_state(store,project,c["work_id"],"fulltext")
        if not a["votes"]:
            legacy[c["status"]]+=1
            continue
        abstract[a["state"]]+=1
        if a["state"]=="include":
            fulltext[f["state"]]+=1
            if f["state"]=="exclude": reasons[f["adjudication"]["reason"]]+=1
    return {"identified_records":len(rows),"by_provider":dict(Counter(r["provider"] for r in rows)),
        "unique_discovered_works":len(discovered),"duplicate_discovery_records":len(rows)-len(discovered),
        "additional_candidates":sum(c["work_id"] not in discovered for c in candidates),
        "total_candidates":len(candidates),"abstract_stage":dict(abstract),"fulltext_stage":dict(fulltext),
        "legacy_decisions":dict(legacy),"fulltext_exclusion_reasons":dict(reasons),
        "final_candidate_status":dict(Counter(c["status"] for c in candidates)),
        "note":"PRISMA-oriented local counts, not a certified PRISMA diagram. Works are not necessarily unique studies. Failed searches and external records are not included."}

def review_export(store,project):
    return {key:store.rows(f"SELECT * FROM {table} WHERE project_id=? ORDER BY {order}",(project,))
        for key,table,order in [
            ("reviewers","reviewers","name"),("votes","review_votes","id"),("adjudications","adjudications","id"),
            ("fields","extraction_fields","name"),("extractions","extraction_events","id"),("bias","bias_events","id")
        ]} | {"flow":flow(store,project)}

def audit_review(store):
    failures=[]
    for row in store.rows("SELECT e.*,d.content,d.work_id AS source_work FROM extraction_events e JOIN documents d ON d.id=e.document_id"):
        if row["work_id"]!=row["source_work"] or not 0<=row["start"]<row["end"]<=len(row["content"]) or row["quote"]!=row["content"][row["start"]:row["end"]]:
            failures.append("extraction:"+str(row["id"]))
    for a in store.rows("SELECT * FROM adjudications"):
        try:
            ids=json.loads(a["vote_ids"])
            if not isinstance(ids,list) or len(ids)<2 or any(type(i) is not int for i in ids) or ids!=sorted(set(ids)):
                raise ValueError("Invalid vote IDs")
            votes=[store.one("SELECT * FROM review_votes WHERE id=?",(i,)) for i in ids]
            if any((v["project_id"],v["work_id"],v["stage"])!=(a["project_id"],a["work_id"],a["stage"]) or v["reviewer"]==a["adjudicator"] or v["at"]>a["at"] or v["parent_adjudication"]!=a["parent_adjudication"] for v in votes):
                raise ValueError("Invalid adjudication vote provenance")
            if len({v["reviewer"] for v in votes})!=len(votes): raise ValueError("Duplicate reviewer")
        except (ValueError,TypeError,KeyError):
            failures.append("adjudication:"+str(a["id"]))
    for c in store.rows("SELECT DISTINCT project_id,work_id FROM review_votes"):
        try:
            a=stage_state(store,c["project_id"],c["work_id"],"abstract")
            f=stage_state(store,c["project_id"],c["work_id"],"fulltext")
            expected="exclude" if a["state"]=="exclude" else f["state"] if a["state"]=="include" and f["state"] in {"include","exclude"} else "pending"
            actual=store.one("SELECT status FROM candidates WHERE project_id=? AND work_id=?",(c["project_id"],c["work_id"]))["status"]
            if expected!=actual: failures.append("review-state:"+c["work_id"])
        except (ValueError,TypeError,KeyError):
            failures.append("review-state:"+c["work_id"])
    return failures
