import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from aetherscholar.model import Work
from aetherscholar.store import Store,SCHEMA
from aetherscholar.literature import paged_discover,citation_graph
from aetherscholar.fulltext import acquire,extract_jats,search_documents

ITEM={"source":"MED","id":"123","pmcid":"PMC123","isOpenAccess":"Y","title":"Article","doi":"10.1234/abc","pubYear":"2025","abstractText":"Example"}
XML=b'''<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>
<article-id pub-id-type="pmc">123</article-id><article-id pub-id-type="doi">10.1234/abc</article-id>
<permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"><license-p>CC BY</license-p></license></permissions>
</article-meta></front><body><sec><title>Results</title><p>Immune <italic>response</italic> improved.</p><p>Further evidence.</p></sec></body></article>'''

def pmc_payload(items,cursor=None):
    return json.dumps({"resultList":{"result":items},"nextCursorMark":cursor}).encode()

class LiteratureTests(unittest.TestCase):
    def test_pagination_cursor_and_history(self):
        requests=[]
        def transport(url,headers):
            q=parse_qs(urlsplit(url).query)
            requests.append(q["cursorMark"][0])
            self.assertEqual(q["query"],["immune"])
            return pmc_payload([ITEM],"next") if len(requests)==1 else pmc_payload([],None)
        with Store(":memory:") as s:
            p=s.project("Review","Question")
            out=paged_discover(s,"immune",["europepmc"],1,4,p,transport,sleep=lambda _:None)
            self.assertEqual(requests,["*","next"])
            self.assertEqual([x["count"] for x in out],[1,0])
            self.assertEqual([x["page"] for x in s.report(p)["searches"]],[1,2])
            self.assertEqual(s.report(p)["counts"]["pending"],1)

    def test_offset_and_repeat_preserve_first_page(self):
        requests=[]
        def transport(url,headers):
            requests.append(parse_qs(urlsplit(url).query)["offset"][0])
            return json.dumps({"message":{"items":[{"DOI":"10.1234/abc","title":["Study"]}]}}).encode()
        with Store(":memory:") as s:
            out=paged_discover(s,"study",["crossref"],1,3,transport=transport,sleep=lambda _:None)
            self.assertEqual(requests,["0","1"])
            self.assertEqual([x["status"] for x in out],["ok","failed"])
            self.assertEqual(len(s.rows("SELECT * FROM works")),1)

    def test_failed_page_atomicity(self):
        def transport(url,headers):
            return pmc_payload([ITEM,{**ITEM,"id":"456","doi":"broken"}])
        with Store(":memory:") as s:
            result=paged_discover(s,"study",["europepmc"],2,1,transport=transport)
            self.assertEqual(result[0]["status"],"failed")
            self.assertEqual(s.rows("SELECT * FROM works"),[])

    def test_graph_unresolved_and_resolved(self):
        with Store(":memory:") as s:
            w=s.add_work(Work("crossref","a","A",doi="10.1234/a"),{"reference":[{"DOI":"10.1234/B"},{"DOI":"broken"}]})
            g=citation_graph(s)
            self.assertEqual(g["edges"][0]["source"],w)
            self.assertIsNone(g["edges"][0]["target_work_id"])
            b=s.add_work(Work("manual","b","B",doi="10.1234/b"))
            self.assertEqual(citation_graph(s)["edges"][0]["target_work_id"],b)
            p=s.project("P","Question")
            s.candidate(p,w)
            edge=citation_graph(s,p)["edges"][0]
            self.assertFalse(edge["target_in_scope"])
            self.assertEqual(edge["target_work_id"],b)

    def test_acquisition_search_provenance_and_tamper(self):
        with Store(":memory:") as s:
            p=s.project("P","Question")
            paged_discover(s,"test",["europepmc"],2,1,p,lambda u,h:pmc_payload([ITEM]))
            w=s.rows("SELECT id FROM works")[0]["id"]
            result=acquire(s,w,"PMC123",lambda u,h:XML)
            self.assertEqual(result["license"],"CC-BY-4.0")
            self.assertEqual(len(result["document_ids"]),2)
            self.assertEqual(search_documents(s,"immune response",project=p)[0]["id"],result["document_ids"][0])
            self.assertEqual(result["acquisition_id"],acquire(s,w,"PMC123",lambda u,h:XML)["acquisition_id"])
            self.assertTrue(s.audit()["ok"])
            self.assertEqual(len(s.export(p)["acquisitions"]),1)
            json.dumps(s.export(p))
            s.db.execute("DELETE FROM acquisition_documents")
            s.db.commit()
            self.assertFalse(s.audit()["ok"])

    def test_reject_bad_identity_license_and_xml(self):
        for raw in [XML.replace(b">123<",b">456<"),XML.replace(b"10.1234/abc",b"10.1234/other"),
                    XML.replace(b"/by/4.0/",b"/by-nc/4.0/"),XML.replace(b"xlink:href",b"unknown"),
                    b'<!DOCTYPE article [<!ENTITY x "x">]>'+XML,
                    ('<!DOCTYPE article>'+XML.decode()).encode("utf-16")]:
            with self.assertRaises((ValueError,SyntaxError)):
                extract_jats(raw,"PMC123","10.1234/abc")

    def test_no_matching_metadata_no_request(self):
        with Store(":memory:") as s:
            w=s.add_work(Work("manual","x","Study"))
            with self.assertRaises(ValueError): acquire(s,w,"PMC123",lambda u,h:self.fail("Unexpected network"))

    def test_migration_existing_v1_documents(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"old.sqlite"
            with sqlite3.connect(path) as old:
                old.executescript(SCHEMA+"\nPRAGMA user_version=1;")
                old.execute("INSERT INTO works VALUES(?,?,?,?,?,?,?,?,?)",("old","Study","[]",None,"","","","",""))
                old.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)",("d","old","page","migration searchable","hash","now"))
            old.close()
            with Store(path) as s:
                self.assertEqual(s.db.execute("PRAGMA user_version").fetchone()[0],3)
                self.assertEqual(search_documents(s,"searchable")[0]["id"],"d")
            with Store(path) as s:
                self.assertEqual(len(search_documents(s,"migration")),1)

    def test_document_fts_scope_and_updates(self):
        with Store(":memory:") as s:
            w=s.add_work(Work("manual","w","Study"))
            p=s.project("P","Question")
            d=s.add_document(w,"page","alpha beta")
            self.assertEqual(search_documents(s,"alpha",project=p),[])
            s.candidate(p,w)
            self.assertEqual(search_documents(s,"alpha",project=p)[0]["id"],d)
            s.db.execute("UPDATE documents SET content='gamma' WHERE id=?",(d,))
            s.db.commit()
            self.assertEqual(search_documents(s,"alpha"),[])
            self.assertEqual(search_documents(s,"gamma")[0]["id"],d)
