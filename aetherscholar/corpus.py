"""Deterministic, bounded batch ingestion of local books and documents."""
from __future__ import annotations
import hashlib
import os
import tempfile
from pathlib import Path
from .model import Work
from .exports import read_document

SUFFIXES={".txt",".text",".md",".pdf",".epub"}

def candidates(root,max_files):
    root=Path(root).resolve(strict=True)
    if not root.is_dir(): raise ValueError("Corpus path must be a directory")
    found=[]
    visited=0
    for folder,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if not Path(folder,d).is_symlink())
        for name in sorted(files):
            visited+=1
            if visited>100000: raise ValueError("Directory traversal exceeds 100,000 files")
            p=Path(folder,name)
            if p.suffix.lower() not in SUFFIXES or p.is_symlink() or not p.is_file(): continue
            found.append(p)
            if len(found)>max_files: raise ValueError("Corpus exceeds file limit; select a smaller directory or raise --max-files")
    return root,sorted(found,key=lambda p:p.relative_to(root).as_posix())

def ingest(store,root,project=None,max_files=10000):
    if type(max_files) is not int or not 1<=max_files<=10000: raise ValueError("File limit must be 1–10,000")
    if project is not None: store.one("SELECT id FROM projects WHERE id=?",(project,))
    root,paths=candidates(root,max_files)
    results=[]
    for path in paths:
        relative=path.relative_to(root).as_posix()
        try:
            # Hash the exact bytes subsequently parsed, not a second read of
            # a potentially changed source file. Each file commits independently.
            with path.open("rb") as f: raw=f.read(64_000_001)
            if len(raw)>64_000_000: raise ValueError("Input file exceeds 64 MB")
            sha=hashlib.sha256(raw).hexdigest()
            with tempfile.TemporaryDirectory() as tmp:
                local=Path(tmp)/("source"+path.suffix.lower())
                local.write_bytes(raw)
                docs=read_document(local)
                if path.suffix.lower() in {".txt",".text",".md"}: docs=[("text",content) for _,content in docs]
            work=Work("local-file",sha,path.stem)
            with store.db:
                store.db.execute("BEGIN IMMEDIATE")
                wid,_=store._upsert(work,{"file_sha256":sha,"source_name":relative})
                if project is not None: store._candidate(project,wid)
                # add_documents uses a transaction context; inline its existing
                # immutable identity formula to keep this entire file atomic.
                from .model import canonical,digest
                from .store import now
                for locator,content in docs:
                    if not locator.strip() or not content.strip() or len(content.encode("utf-8"))>16_000_000:
                        raise ValueError("Invalid source text")
                    sha_text=digest(content)
                    doc_id=digest(canonical([wid,locator,sha_text]))
                    store.db.execute("INSERT OR IGNORE INTO documents VALUES(?,?,?,?,?,?)",(doc_id,wid,locator,content,sha_text,now()))
            results.append({"path":relative,"status":"ok","work_id":wid,"sha256":sha,"documents":len(docs)})
        except (OSError,ValueError,TypeError,KeyError,SyntaxError,RuntimeError) as exc:
            results.append({"path":relative,"status":"failed","error":type(exc).__name__+": "+str(exc)[:300]})
    return {"files":len(paths),"succeeded":sum(x["status"]=="ok" for x in results),"failed":sum(x["status"]=="failed" for x in results),"results":results}
