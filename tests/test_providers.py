import json
import unittest
from aetherscholar.store import Store
from aetherscholar.providers import discover,crossref,arxiv,openalex,reconstruct

CROSSREF={"message":{"items":[{"DOI":"10.1234/AB","title":["Study"],"author":[{"given":"Jane","family":"Doe"}],"published":{"date-parts":[[2024]]},"abstract":"<p>Evidence</p>"}]}}
OPENALEX={"results":[{"id":"https://openalex.org/W1","display_name":"Study","publication_year":2024,"doi":"https://doi.org/10.1234/ab","abstract_inverted_index":{"Some":[0],"evidence":[1]}}]}
ARXIV=b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"><entry><id>http://arxiv.org/abs/2401.12345v2</id><title>Preprint</title><published>2024-01-01T00:00:00Z</published><summary>Test summary</summary><author><name>Jane Doe</name></author><arxiv:doi>10.1234/ab</arxiv:doi></entry></feed>"""

def transport(url,headers):
    if "api.crossref.org" in url: return json.dumps(CROSSREF).encode()
    if "api.openalex.org" in url: return json.dumps(OPENALEX).encode()
    if "export.arxiv.org" in url: return ARXIV
    raise AssertionError("Unexpected URL")

class ProviderTests(unittest.TestCase):
    def test_parser_contracts(self):
        self.assertEqual(crossref("study",2,transport)[0][0].authors,["Jane Doe"])
        self.assertEqual(crossref("study",2,transport)[0][0].abstract,"Evidence")
        self.assertEqual(arxiv("study",2,transport)[0][0].year,2024)
        self.assertEqual(openalex("study",2,transport)[0][0].abstract,"Some evidence")

    def test_discovery_dedup_provenance(self):
        with Store(":memory:") as s:
            p=s.project("Study","Question")
            result=discover(s,"study",["crossref","openalex","arxiv"],2,p,transport)
            self.assertEqual([r["status"] for r in result],["ok"]*3)
            self.assertEqual(len(s.rows("SELECT * FROM works")),1)
            self.assertEqual(len(s.rows("SELECT * FROM snapshots")),3)
            self.assertEqual(len(s.export(p)["search_results"]),3)
            self.assertEqual(s.report(p)["counts"]["pending"],1)
            self.assertTrue(s.audit()["ok"])

    def test_partial_provider_failure(self):
        def broken(url,headers):
            if "openalex" in url: raise OSError("private URL")
            return transport(url,headers)
        with Store(":memory:") as s:
            out=discover(s,"study",["openalex","crossref"],2,transport=broken)
            self.assertEqual([r["status"] for r in out],["failed","ok"])
            self.assertNotIn("private URL",str(out))
            self.assertEqual(len(s.rows("SELECT * FROM searches")),2)

    def test_malformed_provider_is_atomic(self):
        invalid={"message":{"items":[CROSSREF["message"]["items"][0],{"DOI":"not-a-doi","title":["Bad"]}]}}
        with Store(":memory:") as s:
            out=discover(s,"study",["crossref"],2,transport=lambda u,h:json.dumps(invalid).encode())
            self.assertEqual(out[0]["status"],"failed")
            self.assertEqual(s.rows("SELECT * FROM works"),[])
            self.assertEqual(s.rows("SELECT * FROM snapshots"),[])

    def test_abstract_index_bounds(self):
        with self.assertRaises(ValueError): reconstruct({"a":[999999999]})
        with self.assertRaises(ValueError): reconstruct({"a":[0],"b":[0]})
        self.assertEqual(reconstruct({"a":[0],"b":[2]}),"a [gap] b")

    def test_xml_dtd_rejected(self):
        with self.assertRaises(ValueError): arxiv("a",1,lambda u,h:b'<!DOCTYPE feed [<!ENTITY x "x">]><feed/>')
