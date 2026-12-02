"""Non-destructive, audited SQLite snapshot and recovery for trusted local libraries."""
from __future__ import annotations
import hashlib
import os
import sqlite3
import tempfile
import time
from pathlib import Path
from .store import Store

SCHEMA_VERSION=3

def file_sha256(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()

def readonly(path):
    path=Path(path).resolve(strict=True)
    if not path.is_file(): raise ValueError("Database must be a regular file")
    with path.open("rb") as f:
        if f.read(16)!=b"SQLite format 3\x00": raise ValueError("Not a SQLite database")
    db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=15)
    try:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        return db
    except Exception:
        db.close()
        raise

def schema_signature(db):
    return [tuple(x) for x in db.execute("""SELECT type,name,tbl_name,sql FROM sqlite_master
        WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name""")]

def validate_schema(db):
    if db.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
        raise ValueError("Unsupported recovery schema; migrate a trusted older library first")
    with Store(":memory:") as expected:
        if schema_signature(db)!=schema_signature(expected.db):
            raise ValueError("Unexpected library schema")

def validate_snapshot(path):
    db=readonly(path)
    try:
        db.execute("BEGIN")
        validate_schema(db)
        s=Store.__new__(Store)
        s.db=db
        result=s.audit()
        if not result["ok"]: raise ValueError("Library integrity audit failed: "+", ".join(result["failures"][:5]))
        return {"schema":SCHEMA_VERSION,"works":db.execute("SELECT COUNT(*) FROM works").fetchone()[0],
                "projects":db.execute("SELECT COUNT(*) FROM projects").fetchone()[0],
                "documents":db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]}
    finally:
        db.close()

def absent_destination(path):
    if any(os.path.lexists(str(path)+suffix) for suffix in ("","-wal","-shm","-journal")):
        raise FileExistsError("Destination or SQLite sidecar already exists")

def snapshot(source,destination,*,expected_sha256=None,restore=False):
    """Create a new verified standalone database; never replace an existing path."""
    src=Path(source).resolve(strict=True)
    dest=Path(destination).absolute()
    absent_destination(dest)
    if not dest.parent.is_dir(): raise ValueError("Destination parent must exist")
    if restore and any(os.path.lexists(str(src)+suffix) for suffix in ("-wal","-shm","-journal")):
        raise ValueError("Restore requires a standalone backup without sidecars")
    if expected_sha256 is not None:
        if not restore: raise ValueError("Expected checksum applies only to restore")
        if not isinstance(expected_sha256,str) or len(expected_sha256)!=64 or any(c not in "0123456789abcdef" for c in expected_sha256):
            raise ValueError("Expected SHA-256 must be 64 lowercase hexadecimal characters")
    fd,temp=tempfile.mkstemp(prefix=".aetherscholar-",suffix=".sqlite",dir=dest.parent)
    os.close(fd)
    tmp=Path(temp)
    try:
        # For restore, copy exact bytes first, then verify the copied snapshot.
        # This also makes the expected hash refer to precisely the restored input.
        if restore:
            with src.open("rb") as inp,tmp.open("wb") as out:
                while chunk:=inp.read(1024*1024): out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            if expected_sha256 and file_sha256(tmp)!=expected_sha256:
                raise ValueError("Backup checksum mismatch")
        else:
            db=readonly(src)
            target=sqlite3.connect(tmp)
            try:
                db.execute("BEGIN")
                validate_schema(db)
                deadline=time.monotonic()+120
                def progress(status,remaining,total):
                    if time.monotonic()>deadline: raise TimeoutError("Snapshot copy exceeded deadline")
                db.backup(target,pages=256,progress=progress,sleep=0.05)
                target.execute("PRAGMA journal_mode=DELETE")
            finally:
                target.close()
                db.close()
        counts=validate_snapshot(tmp)
        # Validate FTS5 external-content consistency on the private copy.
        check=sqlite3.connect(tmp)
        try:
            check.execute("BEGIN")
            for table in ("work_fts","document_fts"):
                check.execute(f"INSERT INTO {table}({table},rank) VALUES('integrity-check',1)")
        finally:
            check.rollback()
            check.close()
        # Read-only validation should not produce journals for a standalone file.
        if any(os.path.lexists(str(tmp)+s) for s in ("-wal","-shm","-journal")):
            raise ValueError("Snapshot is not standalone")
        with tmp.open("rb+") as f: os.fsync(f.fileno())
        sha=file_sha256(tmp)
        absent_destination(dest)
        # Same-directory hard link publishes a fully prepared file atomically and
        # fails if destination exists. No overwrite fallback on unsupported FS.
        os.link(tmp,dest)
        return {"path":str(dest),"sha256":sha,**counts,"operation":"restore" if restore else "backup"}
    finally:
        for suffix in ("","-wal","-shm","-journal"):
            Path(str(tmp)+suffix).unlink(missing_ok=True)

def backup(source,destination):
    return snapshot(source,destination)

def restore(source,destination,expected_sha256=None):
    return snapshot(source,destination,expected_sha256=expected_sha256,restore=True)
