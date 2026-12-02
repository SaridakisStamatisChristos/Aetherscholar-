import http.client
import json
import re
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode
from aetherscholar.store import Store
from aetherscholar.model import Work
from aetherscholar.studio import make_server

class StudioHTTPTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"studio.sqlite"
        with Store(self.path) as s:
            self.p=s.project("Test <script>","Question")
            self.w=s.add_work(Work("manual","w","Work"))
            s.candidate(self.p,self.w)
            self.d=s.add_document(self.w,"page","Exact text")
        self.server=make_server(self.path,0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join,2)
        self.addCleanup(self.server.shutdown)
        self.host=f"127.0.0.1:{self.server.server_port}"
        self.origin="http://"+self.host
        status,body,headers=self.request("GET","/")
        self.assertEqual(status,200)
        self.assertIn(b"Test &lt;script&gt;",body)
        self.assertNotIn(b"<script>",body)
        self.token=re.search(rb'name="token" value="([^"]+)"',body).group(1).decode()

    def request(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            c.request(method,path,body,headers or {})
            response=c.getresponse()
            return response.status,response.read(),dict(response.getheaders())
        finally: c.close()

    def post(self,fields,origin=None,token=None):
        body=urlencode({"token":self.token if token is None else token,**fields})
        return self.request("POST","/action",body,{"Origin":self.origin if origin is None else origin,"Content-Type":"application/x-www-form-urlencoded"})

    def test_post_rejects_origin_token_and_host(self):
        fields={"action":"claim","project":self.p,"statement":"Attack"}
        self.assertEqual(self.post(fields,origin="https://evil.example")[0],403)
        self.assertEqual(self.post(fields,token="bad")[0],403)
        self.assertEqual(self.request("GET","/",headers={"Host":"evil.example"})[0],403)
        with Store(self.path) as s: self.assertEqual(s.rows("SELECT * FROM claims"),[])

    def test_create_claim_and_link_exact_evidence(self):
        result=self.post({"action":"claim","project":self.p,"statement":"A claim"})
        self.assertEqual(result[0],303)
        with Store(self.path) as s: c=s.rows("SELECT id FROM claims")[0]["id"]
        base={"action":"quote","project":self.p,"work":self.w,"document":self.d,"claim":c,"stance":"supports"}
        self.assertEqual(self.post({**base,"quote":"Invented text"})[0],400)
        self.assertEqual(self.post({**base,"quote":"Exact text"})[0],303)
        status,body,headers=self.request("GET",f"/export?project={self.p}")
        self.assertEqual(status,200)
        self.assertIn("attachment",headers["Content-Disposition"])
        self.assertEqual(json.loads(body)["report"]["claims"][0]["evidence"][0]["quote"],"Exact text")

    def test_get_has_no_write_action_and_duplicate_form_rejected(self):
        self.assertEqual(self.request("GET","/action?action=claim")[0],404)
        body=urlencode({"token":self.token,"action":"claim","project":self.p,"statement":"test"})+"&action=project"
        self.assertEqual(self.request("POST","/action",body,{"Origin":self.origin,"Content-Type":"application/x-www-form-urlencoded"})[0],400)
        with Store(self.path) as s: self.assertEqual(s.rows("SELECT * FROM claims"),[])

    def test_project_boundary(self):
        with Store(self.path) as s:
            other=s.project("Other","Question")
            s.candidate(other,self.w)
            claim=s.claim(other,"Wrong project")
        fields={"action":"quote","project":self.p,"work":self.w,"document":self.d,"claim":claim,"stance":"supports","quote":"Exact text"}
        self.assertEqual(self.post(fields)[0],400)
        self.assertEqual(self.request("GET",f"/?project={self.p}&work=unknown")[0],400)
