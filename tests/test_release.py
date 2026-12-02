import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from aetherscholar.store import Store,SCHEMA,MIGRATION_2
from aetherscholar.model import Work
from aetherscholar import recovery,corpus,qualification
from aetherscholar.epub import read_epub
from aetherscholar.cli import main

def make_epub(path,href="chapter.xhtml",html="<html><body><h1>Chapter</h1><p>Greek α evidence.</p><script>hidden</script></body></html>",encrypted=False):
    with zipfile.ZipFile(path,"w") as z:
        z.writestr("mimetype","application/epub+zip")
        z.writestr("META-INF/container.xml",'<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
        z.writestr("OPS/book.opf",f'<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="c" href="{href}" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c"/></spine></package>')
        z.writestr("OPS/chapter.xhtml",html)
        if encrypted: z.writestr("META-INF/encryption.xml","<encrypted/>")

class ReleaseTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)

    def test_backup_live_wal_roundtrip(self):
        db=self.root/"live.sqlite"
        target=self.root/"backup.sqlite"
        restored=self.root/"restored.sqlite"
        with Store(db) as s:
            p=s.project("P","Question")
            w=s.add_work(Work("manual","a","A"))
            s.candidate(p,w)
            s.screen(p,w,"include","Reason")
            d=s.add_document(w,"page","Evidence")
            c=s.claim(p,"Claim")
            s.link(c,d,0,8,"supports")
            expected=s.export(p)
            self.assertTrue(Path(str(db)+"-wal").exists())
            result=recovery.backup(db,target)
            self.assertEqual(result["documents"],1)
            s.add_document(w,"another","Later change")
            with Store(db) as current:
                self.assertEqual(len(current.export(p)["documents"]),2)
        recovery.restore(target,restored,result["sha256"])
        with Store(restored) as s:
            self.assertEqual(expected,s.export(p))
            self.assertTrue(s.audit()["ok"])
            self.assertEqual(s.search("A")[0]["id"],w)

    def test_backup_no_overwrite_and_invalid_input(self):
        db=self.root/"library.sqlite"
        with Store(db): pass
        existing=self.root/"existing"
        existing.write_bytes(b"keep")
        with self.assertRaises(FileExistsError): recovery.backup(db,existing)
        self.assertEqual(existing.read_bytes(),b"keep")
        bad=self.root/"bad.sqlite"
        bad.write_bytes(b"not sqlite")
        dest=self.root/"dest.sqlite"
        with self.assertRaises(ValueError): recovery.backup(bad,dest)
        self.assertFalse(dest.exists())
        with self.assertRaises(FileNotFoundError): recovery.backup(self.root/"missing.sqlite",dest)
        self.assertFalse((self.root/"missing.sqlite").exists())
        self.assertFalse(dest.exists())

    def test_restore_checksum_and_sidecar(self):
        db=self.root/"library.sqlite"
        with Store(db): pass
        target=self.root/"backup.sqlite"
        recovery.backup(db,target)
        dest=self.root/"restored.sqlite"
        with self.assertRaises(ValueError): recovery.restore(target,dest,"0"*64)
        self.assertFalse(dest.exists())
        Path(str(dest)+"-wal").write_bytes(b"stale")
        with self.assertRaises(FileExistsError): recovery.restore(target,dest)

    def test_restore_schema_mismatch_and_tamper(self):
        db=self.root/"library.sqlite"
        with Store(db) as s:
            w=s.add_work(Work("manual","a","A"))
            s.add_document(w,"page","Evidence")
        bad=self.root/"backup.sqlite"
        recovery.backup(db,bad)
        with sqlite3.connect(bad) as c:
            c.execute("UPDATE documents SET content='tampered'")
        c.close()
        dest=self.root/"restored.sqlite"
        with self.assertRaises(ValueError): recovery.restore(bad,dest)
        self.assertFalse(dest.exists())
        other=self.root/"other.sqlite"
        with sqlite3.connect(other) as c:
            c.execute("PRAGMA user_version=3")
            c.execute("CREATE TABLE unrelated(a)")
        c.close()
        with self.assertRaises(ValueError): recovery.backup(other,dest)
        self.assertFalse(dest.exists())

    def test_fts_index_corruption_blocks_backup(self):
        db=self.root/"library.sqlite"
        with Store(db) as s:
            w=s.add_work(Work("manual","a","A"))
            s.add_document(w,"page","Evidence")
            s.db.execute("INSERT INTO document_fts(document_fts) VALUES('delete-all')")
            s.db.commit()
        dest=self.root/"backup.sqlite"
        with self.assertRaises(sqlite3.DatabaseError): recovery.backup(db,dest)
        self.assertFalse(dest.exists())

    def test_atomic_migration_rollback(self):
        db=self.root/"old.sqlite"
        old=sqlite3.connect(db)
        old.executescript(SCHEMA+MIGRATION_2+"PRAGMA user_version=2;")
        old.execute("INSERT INTO projects VALUES(1,'Existing','Question','','now')")
        old.commit()
        old.close()
        with patch("aetherscholar.review.MIGRATION_3","CREATE TABLE partial(x);\nINVALID SQL;\n"):
            with self.assertRaises(sqlite3.Error): Store(db)
        old=sqlite3.connect(db)
        self.assertEqual(old.execute("PRAGMA user_version").fetchone()[0],2)
        self.assertEqual(old.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='partial'").fetchone()[0],0)
        old.close()
        with Store(db) as s:
            self.assertEqual(s.report(1)["project"]["name"],"Existing")
            self.assertEqual(s.db.execute("PRAGMA user_version").fetchone()[0],3)

    def test_epub_order_text_and_external_resource(self):
        good=self.root/"good.epub"
        make_epub(good)
        docs=read_epub(good)
        self.assertEqual(docs,[("spine=1:OPS/chapter.xhtml","Chapter\nGreek α evidence.")])
        for name,href,encrypted in [("external","https://example.com/a",False),("escape","../../outside.xhtml",False),("encrypted","chapter.xhtml",True)]:
            p=self.root/(name+".epub")
            make_epub(p,href,encrypted=encrypted)
            with self.assertRaises(ValueError): read_epub(p)

    def test_corpus_dedup_and_isolate_failed_file(self):
        books=self.root/"books"
        books.mkdir()
        (books/"a.txt").write_text("Local unique content",encoding="utf-8")
        (books/"copy.md").write_bytes((books/"a.txt").read_bytes())
        (books/"broken.epub").write_bytes(b"invalid")
        make_epub(books/"valid.epub")
        (books/"ignore.jpg").write_bytes(b"not a book")
        with Store(":memory:") as s:
            p=s.project("Books","Question")
            first=corpus.ingest(s,books,p)
            self.assertEqual((first["files"],first["succeeded"],first["failed"]),(4,3,1))
            self.assertEqual(len(s.rows("SELECT * FROM works")),2)
            self.assertEqual(len(s.rows("SELECT * FROM documents")),2)
            before=s.export(p)
            corpus.ingest(s,books,p)
            self.assertEqual(before,s.export(p))
            self.assertTrue(s.audit()["ok"])
            with self.assertRaises(ValueError): corpus.ingest(s,books,p,max_files=1)

    def test_qualification_fixture(self):
        self.assertTrue(qualification.doctor()["fts5"])
        case=qualification.case_study()
        self.assertTrue(case["restored_export_equal"])
        b=qualification.benchmark(101,2)
        self.assertEqual(b["expected_hits"],2)
        self.assertEqual(b["documents"],101)
        self.assertGreaterEqual(b["ingest_seconds"],0)

    def test_live_smoke_failure_and_success(self):
        def transport(url,headers):
            return json.dumps({"message":{"items":[{"DOI":"10.1234/fixture","title":["Fixture"]}]}}).encode()
        self.assertTrue(qualification.live_smoke(["crossref"],transport)["ok"])
        self.assertFalse(qualification.live_smoke(["crossref"],lambda u,h:b"broken")["ok"])

    def test_cli_recovery_does_not_create_default_database(self):
        path=self.root/"never.sqlite"
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--db",str(path),"doctor"]),0)
        self.assertFalse(path.exists())
        self.assertTrue(json.loads(out.getvalue())["ok"])
