import json
import tempfile
import unittest
from pathlib import Path
from aetherscholar.model import Work,doi,arxiv
from aetherscholar.store import Store
from aetherscholar.exports import import_works,bibtex,ris
from aetherscholar.assistant import evidence_packet,validate_suggestions
from aetherscholar.dashboard import page

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"library.sqlite"
        self.s=Store(self.path)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.s.__exit__)
        self.p=self.s.project("Review","What is supported?","Include relevant")
        self.w=self.s.add_work(Work("manual","a","A retrieval paper",["Alice"],2025,doi="10.1234/ABC"))
        self.s.candidate(self.p,self.w)

    def test_normalization(self):
        self.assertEqual(doi(" https://doi.org/10.1234/ABC "),"10.1234/abc")
        self.assertEqual(arxiv("https://arxiv.org/abs/2401.12345v2"),"2401.12345")
        for value in ("not doi","10.1234/","10.1234/a b"):
            with self.assertRaises(ValueError): doi(value)

    def test_dedup_preserves_raw(self):
        second=self.s.add_work(Work("crossref","abc","Different title",doi="https://doi.org/10.1234/abc",abstract="New detail"),{"original":1})
        self.assertEqual(self.w,second)
        self.assertEqual(len(self.s.rows("SELECT * FROM works")),1)
        self.assertEqual(len(self.s.rows("SELECT * FROM snapshots")),2)
        self.assertEqual(self.s.search("detail")[0]["id"],self.w)
        self.assertEqual(self.s.search("retrieval")[0]["title"],"A retrieval paper")

    def test_no_fuzzy_merge(self):
        other=self.s.add_work(Work("manual","b","A retrieval paper",["Alice"],2025))
        self.assertNotEqual(other,self.w)

    def test_conflicting_aliases_atomic(self):
        other=self.s.add_work(Work("arxiv","x","Preprint",arxiv="2401.12345"))
        with self.assertRaises(ValueError):
            self.s.add_work(Work("new","a","Collision",doi="10.1234/abc",arxiv="2401.12345"))
        self.assertEqual(len(self.s.rows("SELECT * FROM works")),2)
        self.assertEqual(len(self.s.rows("SELECT * FROM snapshots")),2)
        self.assertNotEqual(self.w,other)

    def test_conflicting_canonical_identifiers(self):
        with self.assertRaises(ValueError):
            self.s.add_work(Work("manual","a","Collision",doi="10.1234/other"))
        self.assertEqual(len(self.s.rows("SELECT * FROM aliases")),2)

    def test_screen_history_and_reimport(self):
        self.s.screen(self.p,self.w,"include","Method meets criteria")
        self.s.candidate(self.p,self.w)
        self.assertEqual(self.s.report(self.p)["counts"]["include"],1)
        self.s.screen(self.p,self.w,"exclude","Duplicate trial")
        self.assertEqual([x["status"] for x in self.s.report(self.p)["screening_history"]],["include","exclude"])
        with self.assertRaises(ValueError): self.s.screen(self.p,self.w,"include"," ")

    def test_unicode_exact_quote_and_exclusion(self):
        text="α🙂 Results are uncertain."
        d=self.s.add_document(self.w,"page 1",text)
        c=self.s.claim(self.p,"Results are uncertain")
        ev=self.s.link(c,d,3,len(text),"supports")
        self.assertEqual(self.s.report(self.p)["claims"][0]["evidence"][0]["quote"],"Results are uncertain.")
        self.assertEqual(self.s.report(self.p)["claims"][0]["eligible_support"],0)
        self.s.screen(self.p,self.w,"include","Relevant")
        self.assertEqual(self.s.report(self.p)["claims"][0]["eligible_support"],1)
        self.assertEqual(evidence_packet(self.s,self.p)["evidence"][0]["id"],ev)
        self.s.screen(self.p,self.w,"exclude","Wrong population")
        self.assertEqual(evidence_packet(self.s,self.p)["evidence"],[])
        self.assertTrue(self.s.audit()["ok"])

    def test_invalid_span_and_cross_project(self):
        d=self.s.add_document(self.w,"page 1","one two")
        c=self.s.claim(self.p,"one")
        for start,end in [(-1,2),(0,0),(0,99),(3,4)]:
            with self.assertRaises(ValueError): self.s.link(c,d,start,end,"supports")
        p2=self.s.project("Other","Other question")
        c2=self.s.claim(p2,"one")
        with self.assertRaises(ValueError): self.s.link(c2,d,0,3,"supports")
        self.assertEqual(self.s.rows("SELECT * FROM evidence"),[])

    def test_immutable_versions_and_audit(self):
        d=self.s.add_document(self.w,"page","one two")
        self.assertEqual(d,self.s.add_document(self.w,"page","one two"))
        other=self.s.add_document(self.w,"page","one three")
        self.assertNotEqual(d,other)
        c=self.s.claim(self.p,"one")
        self.s.link(c,d,0,3,"supports")
        self.s.db.execute("UPDATE documents SET content='bad' WHERE id=?",(d,))
        self.s.db.commit()
        self.assertFalse(self.s.audit()["ok"])
        self.assertTrue(any(x.startswith("evidence:") for x in self.s.audit()["failures"]))

    def test_import_atomicity(self):
        path=Path(self.temp.name)/"works.json"
        path.write_text(json.dumps([{"provider":"manual","external_id":"ok","title":"Valid"},{"provider":"manual","external_id":"bad","title":""}]),encoding="utf-8")
        with self.assertRaises(ValueError): import_works(self.s,path,self.p)
        self.assertEqual(len(self.s.rows("SELECT * FROM works")),1)

    def test_search_fts_escaping(self):
        self.assertEqual(self.s.search("retrieval"),self.s.search('"retrieval"'))
        self.assertEqual(self.s.search("!!!"),[])
        self.assertEqual(self.s.search("retrieval OR absent"),[])
        self.assertEqual(self.s.search("Alice")[0]["id"],self.w)

    def test_export_and_reopen(self):
        d=self.s.add_document(self.w,"page","one")
        c=self.s.claim(self.p,"one")
        self.s.link(c,d,0,3,"supports")
        export=self.s.export(self.p)
        self.assertEqual(export,self.s.export(self.p))
        self.assertEqual(len(export["documents"]),1)
        self.assertIn("10.1234/abc",bibtex(export["works"]))
        self.assertIn("DO  - 10.1234/abc",ris(export["works"]))
        with Store(self.path) as second:
            self.assertEqual(second.export(self.p),export)

    def test_dashboard_escapes(self):
        self.s.add_work(Work("manual","html","<script>alert(1)</script>"))
        result=page(self.s)
        self.assertIn("&lt;script&gt;",result)
        self.assertNotIn("<script>",result)

    def test_model_response_not_authority(self):
        value={"suggestions":[{"statement":"Possible result","evidence_ids":[1]}]}
        self.assertIn("unverified",validate_suggestions(value,{1})["status"])
        for ids in ([2],[True],[]):
            with self.assertRaises(ValueError):
                validate_suggestions({"suggestions":[{"statement":"Claim","evidence_ids":ids}]},{1})
