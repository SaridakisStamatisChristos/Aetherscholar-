import tempfile
import sqlite3
import unittest
from pathlib import Path
from aetherscholar.store import Store,SCHEMA,MIGRATION_2
from aetherscholar.model import Work
from aetherscholar import review

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.s=Store(":memory:")
        self.addCleanup(self.s.__exit__)
        self.p=self.s.project("Review","Question")
        self.w=self.s.add_work(Work("manual","a","A study"))
        self.s.candidate(self.p,self.w)
        self.d=self.s.add_document(self.w,"page 1","Sample size: 20. Results uncertain.")
        for name in ("Alice","Bob","Chair"): review.register(self.s,self.p,name)

    def state(self,stage):
        return review.stage_state(self.s,self.p,self.w,stage)["state"]

    def vote(self,stage,who,decision):
        return review.vote(self.s,self.p,self.w,who,stage,decision,"Rationale")

    def decide(self,stage,decision,who="Chair"):
        return review.adjudicate(self.s,self.p,self.w,stage,decision,who,"Final rationale")

    def abstract_include(self):
        self.vote("abstract","Alice","include")
        self.vote("abstract","Bob","include")
        return self.decide("abstract","include")

    def status(self):
        return self.s.report(self.p)["candidates"][0]["status"]

    def test_conflict_requires_third_label(self):
        self.vote("abstract","Alice","include")
        self.assertEqual(self.state("abstract"),"awaiting reviewers")
        with self.assertRaises(ValueError): self.decide("abstract","include")
        self.vote("abstract","Bob","exclude")
        self.assertEqual(self.state("abstract"),"conflict")
        with self.assertRaises(ValueError): self.decide("abstract","include","Alice")
        self.decide("abstract","exclude")
        self.assertEqual(self.status(),"exclude")
        self.assertTrue(self.s.audit()["ok"])

    def test_two_stage_and_dependency_invalidation(self):
        self.s.screen(self.p,self.w,"include","Legacy")
        with self.assertRaises(ValueError): self.vote("fulltext","Alice","include")
        self.abstract_include()
        self.assertEqual(self.status(),"pending")
        self.vote("fulltext","Alice","include")
        self.vote("fulltext","Bob","include")
        final=self.decide("fulltext","include")
        self.assertEqual(self.status(),"include")
        self.assertEqual(final,self.decide("fulltext","include"))
        with self.assertRaises(ValueError): self.s.screen(self.p,self.w,"exclude","Bypass")
        self.vote("abstract","Bob","include")
        self.assertEqual(self.status(),"pending")
        self.decide("abstract","include")
        self.assertEqual(self.state("fulltext"),"awaiting reviewers")
        self.assertEqual(self.status(),"pending")
        self.vote("fulltext","Alice","include")
        self.vote("fulltext","Bob","include")
        self.decide("fulltext","include")
        self.assertEqual(self.status(),"include")
        self.assertTrue(self.s.audit()["ok"])

    def test_fulltext_revision_invalidates_evidence_eligibility(self):
        self.abstract_include()
        self.vote("fulltext","Alice","include")
        self.vote("fulltext","Bob","include")
        self.decide("fulltext","include")
        c=self.s.claim(self.p,"Claim")
        self.s.link(c,self.d,0,15,"supports")
        self.assertEqual(self.s.report(self.p)["claims"][0]["eligible_support"],1)
        self.vote("fulltext","Bob","uncertain")
        self.assertEqual(self.s.report(self.p)["claims"][0]["eligible_support"],0)
        self.assertEqual(self.state("fulltext"),"conflict")

    def test_invalid_reviewer_and_scope(self):
        with self.assertRaises(sqlite3.IntegrityError): self.vote("abstract","Unknown","include")
        p2=self.s.project("Other","Other question")
        review.register(self.s,p2,"Alice")
        with self.assertRaises(sqlite3.IntegrityError): review.vote(self.s,p2,self.w,"Alice","abstract","include","Reason")
        self.assertEqual(self.s.rows("SELECT * FROM review_votes"),[])
        with self.assertRaises(ValueError): self.s.candidate(self.p,None)

    def test_extraction_and_bias_provenance(self):
        review.define_field(self.s,self.p,"n","Sample size")
        eid=review.extract(self.s,self.p,self.w,"n","20",self.d,0,15)
        self.assertEqual(self.s.one("SELECT quote FROM extraction_events WHERE id=?",(eid,))["quote"],"Sample size: 20")
        review.assess_bias(self.s,self.p,self.w,"Selection","unclear","Not reported")
        other=self.s.add_work(Work("manual","other","Other"))
        d2=self.s.add_document(other,"p","Other text")
        with self.assertRaises(ValueError): review.extract(self.s,self.p,self.w,"n","20",d2,0,5)
        self.assertTrue(self.s.audit()["ok"])
        self.assertEqual(len(self.s.export(self.p)["review"]["bias"]),1)
        self.s.db.execute("UPDATE extraction_events SET quote='fake'")
        self.s.db.commit()
        self.assertFalse(self.s.audit()["ok"])

    def test_flow_counts_deduplicated(self):
        w=Work("crossref","a","Paper",doi="10.1234/abc")
        self.s.record_search(self.p,"crossref","q",5,[(w,{"raw":1})])
        self.s.record_search(self.p,"crossref","q",5,[(w,{"raw":1})])
        self.s.record_search(self.p,"arxiv","q",5,error="HTTP error")
        self.abstract_include()
        f=review.flow(self.s,self.p)
        self.assertEqual(f["identified_records"],2)
        self.assertEqual(f["unique_discovered_works"],1)
        self.assertEqual(f["duplicate_discovery_records"],1)
        self.assertEqual(f["additional_candidates"],1)
        self.assertEqual(f["fulltext_stage"]["awaiting reviewers"],1)

    def test_tampered_adjudication_audit(self):
        self.abstract_include()
        self.s.db.execute("UPDATE adjudications SET vote_ids='[1,999]'")
        self.s.db.commit()
        self.assertFalse(self.s.audit()["ok"])

    def test_schema2_migration_preserves_data(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"old.sqlite"
            old=sqlite3.connect(path)
            old.executescript(SCHEMA+MIGRATION_2+"PRAGMA user_version=2;")
            old.execute("INSERT INTO projects VALUES(1,'Existing','Question','','now')")
            old.commit()
            old.close()
            with Store(path) as s:
                self.assertEqual(s.db.execute("PRAGMA user_version").fetchone()[0],3)
                self.assertEqual(s.report(1)["project"]["name"],"Existing")
                self.assertTrue(s.audit()["ok"])
