"""Transactional local library. Exact evidence is never inferred from metadata."""
from __future__ import annotations
import json
import re
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import asdict
from .model import Work, canonical, digest

SCHEMA = """
CREATE TABLE IF NOT EXISTS works(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, authors TEXT NOT NULL,
 year INTEGER, doi TEXT NOT NULL, arxiv TEXT NOT NULL, abstract TEXT NOT NULL,
 venue TEXT NOT NULL, url TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS aliases(
 alias TEXT PRIMARY KEY, work_id TEXT NOT NULL REFERENCES works(id)
);
CREATE TABLE IF NOT EXISTS snapshots(
 id TEXT PRIMARY KEY, work_id TEXT NOT NULL REFERENCES works(id),
 provider TEXT NOT NULL, payload TEXT NOT NULL, retrieved_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS projects(
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, question TEXT NOT NULL,
 criteria TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS candidates(
 project_id INTEGER REFERENCES projects(id), work_id TEXT REFERENCES works(id),
 status TEXT NOT NULL CHECK(status IN ('pending','include','exclude')),
 reason TEXT NOT NULL, PRIMARY KEY(project_id,work_id)
);
CREATE TABLE IF NOT EXISTS screening_events(
 id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, work_id TEXT NOT NULL,
 status TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL,
 FOREIGN KEY(project_id,work_id) REFERENCES candidates(project_id,work_id)
);
CREATE TABLE IF NOT EXISTS documents(
 id TEXT PRIMARY KEY, work_id TEXT NOT NULL REFERENCES works(id),
 locator TEXT NOT NULL, content TEXT NOT NULL, sha256 TEXT NOT NULL,
 added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims(
 id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id),
 statement TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence(
 id INTEGER PRIMARY KEY, claim_id INTEGER NOT NULL REFERENCES claims(id),
 document_id TEXT NOT NULL REFERENCES documents(id),
 start INTEGER NOT NULL, end INTEGER NOT NULL, quote TEXT NOT NULL,
 stance TEXT NOT NULL CHECK(stance IN ('supports','contradicts','context')),
 note TEXT NOT NULL, UNIQUE(claim_id,document_id,start,end,stance),
 CHECK(start >= 0 AND end > start)
);
CREATE TABLE IF NOT EXISTS searches(
 id INTEGER PRIMARY KEY, project_id INTEGER REFERENCES projects(id),
 provider TEXT NOT NULL, query TEXT NOT NULL, requested INTEGER NOT NULL,
 status TEXT NOT NULL, detail TEXT NOT NULL, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS search_results(
 search_id INTEGER REFERENCES searches(id), work_id TEXT REFERENCES works(id),
 snapshot_id TEXT NOT NULL REFERENCES snapshots(id), rank INTEGER NOT NULL,
 PRIMARY KEY(search_id,rank)
);
CREATE INDEX IF NOT EXISTS evidence_claim ON evidence(claim_id);
CREATE INDEX IF NOT EXISTS docs_work ON documents(work_id);
CREATE VIRTUAL TABLE IF NOT EXISTS work_fts USING fts5(title,abstract,authors,content='works',content_rowid='rowid');
CREATE TRIGGER IF NOT EXISTS works_ai AFTER INSERT ON works BEGIN
 INSERT INTO work_fts(rowid,title,abstract,authors) VALUES(new.rowid,new.title,new.abstract,new.authors);
END;
CREATE TRIGGER IF NOT EXISTS works_au AFTER UPDATE ON works BEGIN
 INSERT INTO work_fts(work_fts,rowid,title,abstract,authors) VALUES('delete',old.rowid,old.title,old.abstract,old.authors);
 INSERT INTO work_fts(rowid,title,abstract,authors) VALUES(new.rowid,new.title,new.abstract,new.authors);
END;
CREATE TRIGGER IF NOT EXISTS works_ad AFTER DELETE ON works BEGIN
 INSERT INTO work_fts(work_fts,rowid,title,abstract,authors) VALUES('delete',old.rowid,old.title,old.abstract,old.authors);
END;
"""

MIGRATION_2 = """
CREATE TABLE search_pages(
 search_id INTEGER PRIMARY KEY REFERENCES searches(id), page INTEGER NOT NULL CHECK(page>=1),
 cursor TEXT NOT NULL
);
CREATE TABLE acquisitions(
 id TEXT PRIMARY KEY, work_id TEXT NOT NULL REFERENCES works(id), pmcid TEXT NOT NULL,
 source_uri TEXT NOT NULL, license_url TEXT NOT NULL, sha256 TEXT NOT NULL,
 raw_xml BLOB NOT NULL, snapshot_id TEXT NOT NULL REFERENCES snapshots(id), acquired_at TEXT NOT NULL
);
CREATE TABLE acquisition_documents(
 acquisition_id TEXT REFERENCES acquisitions(id), document_id TEXT REFERENCES documents(id),
 PRIMARY KEY(acquisition_id,document_id)
);
CREATE VIRTUAL TABLE document_fts USING fts5(content,content='documents',content_rowid='rowid');
CREATE TRIGGER documents_ai AFTER INSERT ON documents BEGIN
 INSERT INTO document_fts(rowid,content) VALUES(new.rowid,new.content);
END;
CREATE TRIGGER documents_au AFTER UPDATE ON documents BEGIN
 INSERT INTO document_fts(document_fts,rowid,content) VALUES('delete',old.rowid,old.content);
 INSERT INTO document_fts(rowid,content) VALUES(new.rowid,new.content);
END;
CREATE TRIGGER documents_ad AFTER DELETE ON documents BEGIN
 INSERT INTO document_fts(document_fts,rowid,content) VALUES('delete',old.rowid,old.content);
END;
INSERT INTO document_fts(document_fts) VALUES('rebuild');
INSERT INTO search_pages SELECT id,1,'' FROM searches;
"""

def execute_statements(db,script):
    # executescript implicitly commits a pending transaction. Split only on
    # SQLite's complete-statement boundary (including trigger bodies).
    pending=""
    for line in script.splitlines(keepends=True):
        pending+=line
        if sqlite3.complete_statement(pending):
            db.execute(pending)
            pending=""
    if pending.strip():
        raise ValueError("Incomplete migration statement")

def migrate(db):
    from .review import MIGRATION_3
    with db:
        db.execute("BEGIN IMMEDIATE")
        version=db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0,1,2,3): raise ValueError("Unsupported database schema version")
        for target,script in enumerate((SCHEMA,MIGRATION_2,MIGRATION_3),1):
            if version<target:
                execute_statements(db,script)
                db.execute(f"PRAGMA user_version={target}")

def now():
    return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=15)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, 2, 3):
                raise ValueError("Unsupported database schema version")
            self.db.execute("PRAGMA journal_mode=WAL")
            if version < 3:
                migrate(self.db)
        except Exception:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    def rows(self, sql, args=()):
        return [dict(row) for row in self.db.execute(sql, args)]

    def one(self, sql, args=()):
        row = self.db.execute(sql, args).fetchone()
        if row is None:
            raise ValueError("Record not found")
        return dict(row)

    def _upsert(self, work, raw):
        w = work.normalized()
        aliases = w.aliases()
        found = {row["work_id"] for a in aliases for row in self.rows("SELECT work_id FROM aliases WHERE alias=?", (a,))}
        if len(found) > 1:
            raise ValueError("Identity conflict: aliases resolve to distinct works; manual reconciliation required")
        work_id = next(iter(found)) if found else digest(aliases[0])[:24]
        if found:
            old = self.one("SELECT * FROM works WHERE id=?", (work_id,))
            if (old["doi"] and w.doi and old["doi"] != w.doi) or (old["arxiv"] and w.arxiv and old["arxiv"] != w.arxiv):
                raise ValueError("Conflicting canonical identifiers")
            self.db.execute("""UPDATE works SET authors=?,year=?,doi=?,arxiv=?,abstract=?,venue=?,url=? WHERE id=?""",
                (old["authors"] if json.loads(old["authors"]) else canonical(w.authors), old["year"] or w.year,
                 old["doi"] or w.doi, old["arxiv"] or w.arxiv, old["abstract"] or w.abstract,
                 old["venue"] or w.venue, old["url"] or w.url, work_id))
        else:
            self.db.execute("INSERT INTO works VALUES(?,?,?,?,?,?,?,?,?)",
                (work_id,w.title,canonical(w.authors),w.year,w.doi,w.arxiv,w.abstract,w.venue,w.url))
        for alias in aliases:
            self.db.execute("INSERT OR IGNORE INTO aliases VALUES(?,?)", (alias, work_id))
        payload = canonical({"normalized":asdict(w),"raw":raw})
        snap = digest(canonical([work_id,w.provider,payload]))
        self.db.execute("INSERT OR IGNORE INTO snapshots VALUES(?,?,?,?,?)", (snap,work_id,w.provider,payload,now()))
        return work_id, snap

    def add_work(self, work: Work, raw=None):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            return self._upsert(work, asdict(work) if raw is None else raw)[0]

    def project(self, name, question, criteria=""):
        if not name.strip() or not question.strip():
            raise ValueError("Project name and research question are required")
        with self.db:
            return self.db.execute("INSERT INTO projects(name,question,criteria,created_at) VALUES(?,?,?,?)",
                (name.strip(),question.strip(),criteria,now())).lastrowid

    def _candidate(self, project, work):
        self.one("SELECT id FROM projects WHERE id=?",(project,))
        self.one("SELECT id FROM works WHERE id=?",(work,))
        self.db.execute("INSERT OR IGNORE INTO candidates VALUES(?,?,'pending','')", (project,work))

    def candidate(self, project, work):
        with self.db:
            self._candidate(project,work)

    def record_search(self, project, provider, query, requested, results=None, error=None, page=1, cursor=''):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            run = self.db.execute("INSERT INTO searches(project_id,provider,query,requested,status,detail,at) VALUES(?,?,?,?,?,?,?)",
                (project,provider,query,requested,"failed" if error is not None else "ok",error or "",now())).lastrowid
            self.db.execute('INSERT INTO search_pages VALUES(?,?,?)',(run,page,cursor))
            for rank,(work,raw) in enumerate(results or [],1):
                work_id,snap = self._upsert(work,raw)
                self.db.execute("INSERT INTO search_results VALUES(?,?,?,?)", (run,work_id,snap,rank))
                if project is not None:
                    self._candidate(project,work_id)
            return run

    def screen(self, project, work, status, reason):
        if status not in {"pending","include","exclude"} or not reason.strip():
            raise ValueError("Screening requires a valid decision and nonblank rationale")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.rows("SELECT id FROM review_votes WHERE project_id=? AND work_id=? LIMIT 1",(project,work)):
                raise ValueError("Structured review active; use adjudication")
            cursor = self.db.execute("UPDATE candidates SET status=?,reason=? WHERE project_id=? AND work_id=?",
                (status,reason,project,work))
            if cursor.rowcount != 1:
                raise ValueError("Work is not a candidate in this project")
            self.db.execute("INSERT INTO screening_events(project_id,work_id,status,reason,at) VALUES(?,?,?,?,?)",
                (project,work,status,reason,now()))

    def search(self, query="", limit=50):
        if not 1 <= limit <= 1000:
            raise ValueError("Limit must be between 1 and 1000")
        tokens = re.findall(r"[^\W_]+",query,flags=re.UNICODE)
        if not tokens:
            return self.rows("SELECT * FROM works ORDER BY title,id LIMIT ?", (limit,)) if not query.strip() else []
        if len(tokens) > 64:
            raise ValueError("Search has too many tokens")
        expression = " AND ".join('"' + t + '"' for t in tokens)
        return self.rows("""SELECT w.* FROM work_fts f JOIN works w ON w.rowid=f.rowid
            WHERE work_fts MATCH ? ORDER BY bm25(work_fts),w.id LIMIT ?""",(expression,limit))

    def add_document(self, work, locator, content):
        return self.add_documents(work, [(locator,content)])[0]

    def add_documents(self, work, documents):
        records = []
        with self.db:
            for locator,content in documents:
                if not locator.strip() or not content.strip():
                    raise ValueError("Document locator and nonblank text are required")
                if len(content.encode("utf-8")) > 16_000_000:
                    raise ValueError("Document exceeds 16 MB text limit")
                sha = digest(content)
                doc_id = digest(canonical([work,locator,sha]))
                self.db.execute("INSERT OR IGNORE INTO documents VALUES(?,?,?,?,?,?)",
                    (doc_id,work,locator,content,sha,now()))
                records.append(doc_id)
        return records

    def claim(self, project, statement):
        if not statement.strip():
            raise ValueError("Claim must be nonblank")
        with self.db:
            return self.db.execute("INSERT INTO claims(project_id,statement,created_at) VALUES(?,?,?)",
                (project,statement.strip(),now())).lastrowid

    def link(self, claim, document, start, end, stance, note=""):
        if stance not in {"supports","contradicts","context"}:
            raise ValueError("Invalid stance")
        with self.db:
            row = self.one("SELECT d.*,c.project_id FROM documents d JOIN claims c ON c.id=? JOIN candidates k ON k.project_id=c.project_id AND k.work_id=d.work_id WHERE d.id=?",(claim,document))
            content = row["content"]
            if digest(content) != row["sha256"]:
                raise ValueError("Document integrity failure")
            if not 0 <= start < end <= len(content) or not content[start:end].strip():
                raise ValueError("Invalid evidence span")
            return self.db.execute("INSERT INTO evidence(claim_id,document_id,start,end,quote,stance,note) VALUES(?,?,?,?,?,?,?)",
                (claim,document,start,end,content[start:end],stance,note)).lastrowid

    def report(self, project):
        p = self.one("SELECT * FROM projects WHERE id=?", (project,))
        candidates = self.rows("""SELECT c.*,w.title,w.doi,w.arxiv FROM candidates c JOIN works w ON w.id=c.work_id
            WHERE project_id=? ORDER BY w.id""",(project,))
        counts = {s:sum(c["status"]==s for c in candidates) for s in ("pending","include","exclude")}
        claims = self.rows("SELECT * FROM claims WHERE project_id=? ORDER BY id",(project,))
        for c in claims:
            c["evidence"] = self.rows("""SELECT e.*,d.locator,d.sha256,d.work_id,k.status AS screening_status,w.title,w.doi
                FROM evidence e JOIN documents d ON d.id=e.document_id JOIN works w ON w.id=d.work_id
                JOIN candidates k ON k.work_id=d.work_id AND k.project_id=?
                WHERE claim_id=? ORDER BY e.id""",(project,c["id"]))
            c["eligible_support"] = sum(e["stance"]=="supports" and e["screening_status"]=="include" for e in c["evidence"])
            c["eligible_contradictions"] = sum(e["stance"]=="contradicts" and e["screening_status"]=="include" for e in c["evidence"])
            c["assessment"] = "human review required" if c["eligible_support"] else "no included supporting evidence"
        return {"project":p,"counts":counts,"candidates":candidates,"claims":claims,
                "screening_history":self.rows("SELECT * FROM screening_events WHERE project_id=? ORDER BY id",(project,)),
                "searches":self.rows("SELECT s.*,p.page,p.cursor FROM searches s JOIN search_pages p ON p.search_id=s.id WHERE project_id=? ORDER BY s.id",(project,))}

    def audit(self):
        failures = []
        for d in self.rows("SELECT * FROM documents"):
            sha = digest(d["content"])
            if sha != d["sha256"] or digest(canonical([d["work_id"],d["locator"],sha])) != d["id"]:
                failures.append("document:"+d["id"])
        for e in self.rows("SELECT e.*,d.content FROM evidence e JOIN documents d ON d.id=e.document_id"):
            if not 0 <= e["start"] < e["end"] <= len(e["content"]) or e["quote"] != e["content"][e["start"]:e["end"]]:
                failures.append("evidence:"+str(e["id"]))
        for s in self.rows("SELECT * FROM snapshots"):
            if digest(canonical([s["work_id"],s["provider"],s["payload"]])) != s["id"]:
                failures.append("snapshot:"+s["id"])
        import hashlib
        from .fulltext import extract_jats
        from .literature import BASE
        for a in self.rows("SELECT a.*,w.doi,s.work_id AS snapshot_work,s.provider,s.payload FROM acquisitions a JOIN works w ON w.id=a.work_id JOIN snapshots s ON s.id=a.snapshot_id"):
            try:
                raw=a["raw_xml"]
                sha=hashlib.sha256(raw).hexdigest()
                url,_,docs=extract_jats(raw,a["pmcid"],a["doi"])
                snapshot=json.loads(a["payload"])["raw"]
                if sha!=a["sha256"] or digest(canonical([a["work_id"],a["pmcid"],sha,url]))!=a["id"] or url!=a["license_url"] or a["source_uri"]!=BASE+"/"+a["pmcid"]+"/fullTextXML":
                    raise ValueError("Invalid acquisition identity")
                if a["snapshot_work"]!=a["work_id"] or a["provider"]!="europepmc" or snapshot.get("pmcid")!=a["pmcid"] or snapshot.get("isOpenAccess")!="Y":
                    raise ValueError("Invalid acquisition provenance")
                expected={digest(canonical([a["work_id"],locator,digest(content)])) for locator,content in docs}
                actual={d["document_id"] for d in self.rows("SELECT document_id FROM acquisition_documents WHERE acquisition_id=?",(a["id"],))}
                if expected!=actual: raise ValueError("Missing or unexpected extracted documents")
            except (ValueError,TypeError,KeyError,AttributeError,SyntaxError):
                failures.append("acquisition:"+a["id"])
        # Relational provenance checks complement exact-content hashing.
        for e in self.rows("""SELECT e.id FROM evidence e JOIN claims c ON c.id=e.claim_id
            JOIN documents d ON d.id=e.document_id LEFT JOIN candidates k ON k.project_id=c.project_id AND k.work_id=d.work_id
            WHERE k.work_id IS NULL"""):
            failures.append("evidence-scope:"+str(e["id"]))
        for row in self.rows("""SELECT r.search_id,r.rank FROM search_results r JOIN searches s ON s.id=r.search_id
            JOIN snapshots p ON p.id=r.snapshot_id WHERE r.work_id IS NULL OR r.work_id!=p.work_id OR r.rank IS NULL OR r.rank<1 OR s.status!='ok'"""):
            failures.append("search-provenance:"+str(row["search_id"])+":"+str(row["rank"]))
        for row in self.rows("""SELECT c.project_id,c.work_id FROM candidates c
            LEFT JOIN screening_events e ON e.id=(SELECT MAX(n.id) FROM screening_events n WHERE n.project_id=c.project_id AND n.work_id=c.work_id)
            WHERE c.project_id IS NULL OR c.work_id IS NULL
            OR (e.id IS NULL AND (c.status!='pending' OR c.reason!=''))
            OR (e.id IS NOT NULL AND (e.status!=c.status OR e.reason!=c.reason))"""):
            failures.append("screening-history:"+str(row["project_id"])+":"+str(row["work_id"]))
        for row in self.rows("""SELECT v.id FROM review_votes v LEFT JOIN adjudications a ON a.id=v.parent_adjudication
            WHERE (v.stage='abstract' AND v.parent_adjudication IS NOT NULL)
            OR (v.stage='fulltext' AND (a.id IS NULL OR a.stage!='abstract' OR a.decision!='include'
            OR a.project_id!=v.project_id OR a.work_id!=v.work_id OR a.at>v.at))"""):
            failures.append("review-parent:"+str(row["id"]))
        from .review import audit_review
        failures += audit_review(self)
        failures += ["foreign key:"+str(tuple(row)) for row in self.db.execute("PRAGMA foreign_key_check")]
        integrity = self.db.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            failures.append("sqlite:"+integrity)
        return {"ok":not failures,"failures":failures,"note":"Integrity checks do not establish scholarly truth or source authenticity."}

    def export(self, project):
        report = self.report(project)
        import base64
        acquisitions=self.rows("SELECT a.* FROM acquisitions a JOIN candidates c ON c.work_id=a.work_id WHERE c.project_id=? ORDER BY a.id",(project,))
        for a in acquisitions:
            a["raw_xml_base64"]=base64.b64encode(a.pop("raw_xml")).decode("ascii")
        from .review import review_export
        return {"schema":1,"extension_schema":3,"review":review_export(self,project),"report":report,"acquisitions":acquisitions,
                "acquisition_documents":self.rows("SELECT d.* FROM acquisition_documents d JOIN acquisitions a ON a.id=d.acquisition_id JOIN candidates c ON c.work_id=a.work_id WHERE c.project_id=? ORDER BY d.acquisition_id,d.document_id",(project,)),
                "works":self.rows("SELECT w.* FROM works w JOIN candidates c ON w.id=c.work_id WHERE c.project_id=? ORDER BY w.id",(project,)),
                "aliases":self.rows("SELECT a.* FROM aliases a JOIN candidates c ON a.work_id=c.work_id WHERE c.project_id=? ORDER BY a.alias",(project,)),
                "snapshots":self.rows("SELECT s.* FROM snapshots s JOIN candidates c ON s.work_id=c.work_id WHERE c.project_id=? ORDER BY s.id",(project,)),
                "documents":self.rows("SELECT d.* FROM documents d JOIN candidates c ON d.work_id=c.work_id WHERE c.project_id=? ORDER BY d.id",(project,)),
                "search_results":self.rows("SELECT r.* FROM search_results r JOIN searches s ON s.id=r.search_id WHERE s.project_id=? ORDER BY r.search_id,r.rank",(project,))}
