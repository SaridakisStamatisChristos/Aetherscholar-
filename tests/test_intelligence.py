import copy
import unittest
from aetherscholar.store import Store
from aetherscholar.model import Work,canonical,digest
from aetherscholar import intelligence as i
from aetherscholar.orchestration import research_run
from aetherscholar.studio import render

class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.s=Store(":memory:")
        self.addCleanup(self.s.__exit__)
        self.p=self.s.project("Review","Does immune response improve?","Relevant")
        self.c=self.s.claim(self.p,"Immune response improves")
        self.c2=self.s.claim(self.p,"Sample sizes")
        self.w,self.d,self.ev=self.source("a","Immune response improved in the sample.","supports")
        self.w2,self.d2,self.ev2=self.source("b","Immune response did not improve.","contradicts")
        self.other=self.s.link(self.c2,self.d,0,6,"context")

    def source(self,key,text,stance,status="include"):
        w=self.s.add_work(Work("manual",key,"Immune study "+key))
        self.s.candidate(self.p,w)
        self.s.screen(self.p,w,status,"Reason")
        d=self.s.add_document(w,"page 1",text)
        ev=self.s.link(self.c,d,0,len(text),stance)
        return w,d,ev

    def valid(self):
        return {"items":[{"claim_id":self.c,"statement":"Results are mixed.","evidence_ids":[self.ev,self.ev2]}]}

    def test_plan_and_empty_dossier(self):
        p=self.s.project("Empty","New question")
        self.assertEqual(len(i.plan(self.s,p)["tasks"]),6)
        self.assertEqual(i.synthesize(self.s,p)["assessments"],[])
        with self.assertRaises(ValueError):
            research_run(self.s,p,"model",transport=lambda *a:self.fail("Unexpected model call"))

    def test_retrieval_scope_exact_span_and_order(self):
        self.source("excluded","Immune response unrelated","supports","exclude")
        self.source("pending","Immune response pending","supports","pending")
        other=self.s.add_work(Work("manual","outside","Immune study"))
        self.s.add_document(other,"p","Immune response outside project")
        result=i.retrieve(self.s,self.p,"immune response")
        self.assertEqual(result,i.retrieve(self.s,self.p,"immune response"))
        self.assertEqual({x["work_id"] for x in result["passages"]},{self.w,self.w2})
        for hit in result["passages"]:
            row=self.s.one("SELECT content FROM documents WHERE id=?",(hit["document_id"],))
            self.assertEqual(row["content"][hit["start"]:hit["end"]],hit["quote"])
        self.assertEqual(len(i.retrieve(self.s,self.p,"immune",scope="pending")["passages"]),1)
        self.assertEqual(len(i.retrieve(self.s,self.p,"immune",scope="all")["passages"]),4)

    def test_unicode_retrieval_offsets(self):
        self.source("unicode","α🙂 " + "x "*290 + " immune response "+"y "*500,"context")
        hits=i.retrieve(self.s,self.p,"immune response",50)["passages"]
        self.assertTrue(any("α🙂" in x["quote"] for x in hits))
        for x in hits:
            row=self.s.one("SELECT content FROM documents WHERE id=?",(x["document_id"],))
            self.assertEqual(x["quote"],row["content"][x["start"]:x["end"]])

    def test_query_bounds(self):
        for q in ["","the and", "x"*2001, " ".join("t"+str(n) for n in range(33))]:
            with self.assertRaises(ValueError): i.retrieve(self.s,self.p,q)
        for limit in [0,51,True]:
            with self.assertRaises(ValueError): i.retrieve(self.s,self.p,"immune",limit)

    def test_mixed_works_not_quote_count(self):
        self.s.link(self.c,self.d,0,6,"supports")
        self.s.link(self.c,self.d,0,6,"contradicts")
        result=i.synthesize(self.s,self.p)
        a=result["assessments"][0]
        self.assertEqual(a["status"],"mixed annotated evidence")
        self.assertEqual(a["supporting_works"],[self.w])
        self.assertEqual(a["overlap"],[self.w])
        self.assertEqual(result["context_sha256"],digest(canonical(result["context"])))

    def test_invalid_draft_ids_and_opposition(self):
        context=i.evidence_context(self.s,self.p)
        for ids in [[self.ev],[self.ev2,self.other],[self.ev2,9999],[True,self.ev2],[self.ev2,self.ev2],[]]:
            draft=self.valid()
            draft["items"][0]["evidence_ids"]=ids
            with self.assertRaises(ValueError): i.validate_draft(draft,context)
        draft=self.valid()
        draft["items"].append(copy.deepcopy(draft["items"][0]))
        with self.assertRaises(ValueError): i.validate_draft(draft,context)
        self.assertEqual(i.validate_draft(self.valid(),context),self.valid())

    def test_model_calls_and_readonly(self):
        calls=[]
        before=self.s.export(self.p)
        def model(name,messages):
            calls.append(name)
            self.assertEqual(len(messages),2)
            if name=="writer": return self.valid()
            return {"issues":[{"claim_id":self.c,"concern":"Mixed findings."}]}
        bundle=research_run(self.s,self.p,"writer","critic",model)
        self.assertEqual(calls,["writer","critic"])
        self.assertEqual(before,self.s.export(self.p))
        self.assertTrue(i.audit_bundle(self.s,self.p,bundle)["ok"])
        self.assertIn("unverified",bundle["status"])

    def test_critic_invalid_reference(self):
        def model(name,messages):
            return self.valid() if name=="writer" else {"issues":[{"claim_id":self.c2,"concern":"Wrong scope"}]}
        with self.assertRaises(ValueError): research_run(self.s,self.p,"writer","critic",model)

    def test_bundle_staleness_and_tamper(self):
        bundle=research_run(self.s,self.p,"writer",transport=lambda *a:self.valid())
        forged=copy.deepcopy(bundle)
        forged["draft"]["items"][0]["statement"]="Changed"
        with self.assertRaises(ValueError): i.audit_bundle(self.s,self.p,forged)
        self.s.screen(self.p,self.w2,"exclude","New decision")
        with self.assertRaises(ValueError): i.audit_bundle(self.s,self.p,bundle)

    def test_changed_context_during_model_call(self):
        def model(*args):
            self.s.screen(self.p,self.w2,"exclude","Decision during call")
            return self.valid()
        with self.assertRaises(ValueError): research_run(self.s,self.p,"writer",transport=model)

    def test_integrity_failure_blocks_intelligence(self):
        self.s.db.execute("UPDATE documents SET content='tampered' WHERE id=?",(self.d,))
        self.s.db.commit()
        with self.assertRaises(ValueError): i.synthesize(self.s,self.p)
        with self.assertRaises(ValueError): i.retrieve(self.s,self.p,"immune")

    def test_studio_intelligence_view(self):
        text=render(self.s,"token",{"project":str(self.p),"view":"intelligence","q":"immune"})
        self.assertIn("mixed annotated evidence",text)
        self.assertIn("Immune response did not improve.",text)
        self.assertIn("Retrieve included source passages",text)

    def test_forged_bundle_status_rejected_even_with_recomputed_hash(self):
        bundle=research_run(self.s,self.p,"writer",transport=lambda *a:self.valid())
        bundle["status"]="verified truth"
        bundle["bundle_sha256"]=digest(canonical({k:v for k,v in bundle.items() if k!="bundle_sha256"}))
        with self.assertRaises(ValueError): i.audit_bundle(self.s,self.p,bundle)

    def test_missing_critic_rejected_even_with_recomputed_hash(self):
        bundle=research_run(self.s,self.p,"writer","critic",transport=lambda n,m:self.valid() if n=="writer" else {"issues":[]})
        bundle["critic"]=None
        bundle["bundle_sha256"]=digest(canonical({k:v for k,v in bundle.items() if k!="bundle_sha256"}))
        with self.assertRaises(ValueError): i.audit_bundle(self.s,self.p,bundle)

    def test_model_dependency_failure_does_not_change_data(self):
        before=self.s.export(self.p)
        def unavailable(*a): raise OSError("Local model unavailable")
        with self.assertRaises(OSError): research_run(self.s,self.p,"writer",transport=unavailable)
        self.assertEqual(self.s.export(self.p),before)
