"""License-gated open-access JATS acquisition, exact extraction and local retrieval."""
from __future__ import annotations
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from .model import canonical,digest,doi
from .store import now
from .providers import fetch
from .literature import BASE

LICENSES={"https://creativecommons.org/licenses/by/4.0/":"CC-BY-4.0",
          "https://creativecommons.org/publicdomain/zero/1.0/":"CC0-1.0"}
XLINK="{http://www.w3.org/1999/xlink}href"

def extract_jats(raw,pmcid,expected_doi=""):
    if len(raw)>8_000_000: raise ValueError("XML exceeds size limit")
    text=raw.decode("utf-8-sig")
    if "\x00" in text or "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("Only UTF-8 XML without DTD or entity declarations is supported")
    root=ET.fromstring(text)
    if root.tag!="article": raise ValueError("Expected one JATS article")
    meta=root.find("./front/article-meta")
    if meta is None: raise ValueError("Missing article metadata")
    ids={}
    for node in meta.findall("article-id"):
        kind=node.get("pub-id-type")
        value=(node.text or "").strip()
        if kind in ids and ids[kind]!=value:
            raise ValueError("Conflicting article identifiers")
        ids[kind]=value
    actual=ids.get("pmc") or ids.get("pmcid") or ""
    if actual.isdigit(): actual="PMC"+actual
    if actual!=pmcid: raise ValueError("Full-text PMCID mismatch")
    if expected_doi and ("doi" not in ids or doi(ids["doi"])!=expected_doi):
        raise ValueError("Full-text DOI mismatch")
    license_nodes=meta.findall("./permissions/license")
    if len(license_nodes)!=1: raise ValueError("Exactly one explicit article-level license required")
    url=license_nodes[0].get(XLINK) or ""
    url=url.replace("http://creativecommons.org/","https://creativecommons.org/",1)
    if url not in LICENSES: raise ValueError("License not in supported reuse allowlist")
    # Keep extraction conservative: body paragraphs only, excluding nested
    # tables, captions and supplementary content. Raw XML remains the source.
    body=root.find("body")
    if body is None: raise ValueError("Missing article body")
    docs=[]
    def walk(node,path):
        counters=Counter()
        for child in node:
            counters[child.tag]+=1
            key=f"{path}/{child.tag}[{counters[child.tag]}]"
            if child.tag=="p":
                if any(n.tag in {"fig","table-wrap","table","supplementary-material","media"} for n in child.iter()):
                    continue
                text="".join(child.itertext()).strip()
                if text: docs.append((f"{pmcid}:{key}",text))
            elif child.tag=="sec":
                walk(child,key)
    walk(body,"/article/body")
    if not docs or len(docs)>10000: raise ValueError("Empty or oversized article extraction")
    return url,LICENSES[url],docs

def acquire(store,work_id,pmcid,transport=fetch):
    if not re.fullmatch(r"PMC[0-9]{1,12}",pmcid):
        raise ValueError("Invalid PMCID")
    work=store.one("SELECT * FROM works WHERE id=?",(work_id,))
    snapshots=store.rows("SELECT * FROM snapshots WHERE work_id=? AND provider='europepmc' ORDER BY id",(work_id,))
    matched=[]
    for s in snapshots:
        raw=json.loads(s["payload"])["raw"]
        if raw.get("pmcid")==pmcid and raw.get("isOpenAccess")=="Y":
            matched.append(s)
    if not matched:
        raise ValueError("An open-access Europe PMC snapshot matching this PMCID is required")
    source=BASE+"/"+pmcid+"/fullTextXML"
    raw=transport(source,{})
    license_url,license_name,docs=extract_jats(raw,pmcid,work["doi"])
    # JATS transport bytes are stored losslessly as a BLOB.
    import hashlib
    sha=hashlib.sha256(raw).hexdigest()
    acquisition=digest(canonical([work_id,pmcid,sha,license_url]))
    document_ids=[]
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        store.db.execute("INSERT OR IGNORE INTO acquisitions VALUES(?,?,?,?,?,?,?,?,?)",
            (acquisition,work_id,pmcid,source,license_url,sha,raw,matched[0]["id"],now()))
        for locator,content in docs:
            content_sha=digest(content)
            document_id=digest(canonical([work_id,locator,content_sha]))
            store.db.execute("INSERT OR IGNORE INTO documents VALUES(?,?,?,?,?,?)",
                (document_id,work_id,locator,content,content_sha,now()))
            store.db.execute("INSERT OR IGNORE INTO acquisition_documents VALUES(?,?)",(acquisition,document_id))
            document_ids.append(document_id)
    return {"acquisition_id":acquisition,"license":license_name,"license_url":license_url,"document_ids":document_ids,
        "note":"Article-level license does not establish rights for every third-party component; review before redistribution."}

def search_documents(store,query,limit=20,project=None):
    if not 1<=limit<=100 or len(query)>2000: raise ValueError("Invalid search limits")
    if project is not None: store.one("SELECT id FROM projects WHERE id=?",(project,))
    tokens=list(dict.fromkeys(re.findall(r"[^\W_]+",query.casefold())))
    if not tokens or len(tokens)>32: raise ValueError("Use 1–32 distinct search terms")
    expression=" AND ".join('"'+t+'"' for t in tokens)
    sql="""SELECT d.id,d.work_id,d.locator,d.sha256,w.title,
        snippet(document_fts,0,'[',']',' … ',24) AS excerpt,bm25(document_fts) AS rank
        FROM document_fts JOIN documents d ON d.rowid=document_fts.rowid JOIN works w ON w.id=d.work_id
        WHERE document_fts MATCH ?"""
    params=[expression]
    if project is not None:
        sql+=" AND EXISTS(SELECT 1 FROM candidates c WHERE c.work_id=d.work_id AND c.project_id=?)"
        params.append(project)
    sql+=" ORDER BY rank,d.id LIMIT ?"
    return store.rows(sql,(*params,limit))
