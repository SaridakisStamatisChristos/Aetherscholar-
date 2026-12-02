import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from aetherscholar.cli import main

class CliTests(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            db=path/"db.sqlite"
            def call(*args,code=0):
                out=io.StringIO()
                err=io.StringIO()
                with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
                    status=main(["--db",str(db),*args])
                self.assertEqual(status,code,err.getvalue())
                return json.loads(out.getvalue()) if out.getvalue() else None
            self.assertTrue(call("init")["initialized"])
            p=str(call("project","Review","Question")["project_id"])
            w=call("add","test","Title","--doi","10.1234/test")["work_id"]
            call("candidate",p,w)
            call("screen",p,w,"include","Relevant")
            source=path/"source.txt"
            source.write_text("Evidence. Evidence. Other text.",encoding="utf-8")
            d=call("document",w,str(source))["document_ids"][0]
            c=str(call("claim",p,"Claim")["claim_id"])
            call("quote",c,d,"Evidence.","supports",code=1)
            call("quote",c,d,"invented quote","supports",code=1)
            call("quote",c,d,"Other text.","supports")
            self.assertEqual(call("report",p)["claims"][0]["eligible_support"],1)
            self.assertTrue(call("audit")["ok"])
            output=path/"out.json"
            call("export",p,str(output))
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["schema"],1)
            call("export",p,str(output),code=1)
            call("export",p,str(db),code=1)
            self.assertTrue(call("audit")["ok"])
