import os
import io
import json
import copy
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from app import Handler
from audit import audit,report,model_advice
from history import History
from qa_engine import decorate,compare
from responsive import result,findings
from exports import export_report

class MutableHandler(Handler):
    fixed=False
    def do_GET(self):
        if self.path=="/mutable":
            text=('<html lang="en"><head><title>Fixed</title><meta name="description" content="Test"><meta name="viewport" content="width=device-width"></head><body><h1>Fixed</h1><a href="/mutable-link">Link</a></body></html>' if self.fixed else '<html><head><title>Initial</title></head><body><h1>Initial</h1><a href="/mutable-link">Link</a></body></html>').encode()
            self.send_response(200);self.send_header("Content-Type","text/html");self.end_headers();self.wfile.write(text)
        elif self.path=="/mutable-link":
            self.send_response(200 if self.fixed else 404);self.send_header("Content-Type","text/html");self.end_headers()
        else:super().do_GET()
    def do_HEAD(self):
        if self.path=="/mutable-link":
            self.send_response(200 if self.fixed else 404);self.send_header("Content-Type","text/html");self.end_headers()
        else:super().do_HEAD()

class V3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),MutableHandler)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.base=f"http://127.0.0.1:{cls.server.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close()
    def setUp(self):
        MutableHandler.fixed=False
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"WEBAUDIT_DB":str(Path(self.tmp.name)/"history.db")})
        self.env.start()
    def tearDown(self):
        self.env.stop();self.tmp.cleanup()
    def scan(self,path="/mutable"):
        d=decorate(audit(self.base+path,browser=False));d["summary"]=report(d,"rules");return d
    def api(self,path,body=None,headers=None):
        req=Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers or {"Content-Type":"application/json"})
        with urlopen(req,timeout=30) as r:return json.load(r)
    def test_real_regression_and_history(self):
        h=History();first=h.save(self.scan());self.assertIn("Baseline",first["regression"]["counts"])
        second=h.save(self.scan());self.assertEqual(second["regression"]["counts"]["Recurring"],len(first["test_cases"]))
        MutableHandler.fixed=True
        third=h.save(self.scan())
        statuses={r["title"]:r["status"] for r in third["regression"]["items"]}
        self.assertEqual(statuses["Broken link"],"No longer observed")
        self.assertEqual(statuses["Missing document language"],"No longer observed")
        self.assertEqual(statuses["HTTP connection"],"Recurring")
        self.assertEqual(len(h.list()),3)
        self.assertEqual(h.get(third["audit_id"])["created_at"],third["created_at"])
        self.assertTrue(h.delete(first["audit_id"]));self.assertIsNone(h.get(first["audit_id"]))
    def test_coverage_guard(self):
        first=self.scan();current=copy.deepcopy(first);current["findings"]=[];current["pages"]=[];current["links"]=[]
        diff=compare(current,first)
        self.assertEqual(diff["counts"],{"Not rechecked":len(first["test_cases"])})
        other=self.scan("/demo")
        with self.assertRaises(ValueError):compare(other,first)
    def test_not_rechecked_when_mode_changes(self):
        first=self.scan();current=copy.deepcopy(first);current["findings"]=[];current["pages"][0]["render"]="Chromium"
        self.assertTrue(any(r["status"]=="Not rechecked" and r["title"]=="Missing document language" for r in compare(current,first)["items"]))
    def test_history_is_opt_in_and_api(self):
        body={"url":self.base+"/mutable","authorized":True,"browser":False}
        self.assertNotIn("audit_id",self.api("/api/audit",body))
        self.assertEqual(self.api("/api/history")["audits"],[])
        body["save_history"]=True
        first=self.api("/api/audit",body);second=self.api("/api/audit",body)
        self.assertEqual(len(self.api("/api/history")["audits"]),2)
        self.assertEqual(self.api("/api/history/detail?id="+first["audit_id"])["audit_id"],first["audit_id"])
        diff=self.api("/api/compare",{"current":second["audit_id"],"baseline":first["audit_id"]})
        self.assertIn("Recurring",diff["counts"])
        self.assertTrue(self.api("/api/history/delete",{"id":first["audit_id"]})["deleted"])
        with self.assertRaises(HTTPError):self.api("/api/history",headers={"Origin":"https://foreign.test"})
        with self.assertRaises(HTTPError):self.api("/api/audit",{**body,"authorized":False})
        with self.assertRaises(HTTPError):self.api("/api/audit",{**body,"responsive":True})
    def test_viewport_findings(self):
        layout={"viewport_width":390,"document_width":950,"overflow_px":560,"overflow_elements":[{"element":"article","width":920}],"broken_image_count":1,"broken_images":[{"element":"img","source":"missing.png"}]}
        view=result("Mobile",{"layout":layout})
        fs=findings(self.base+"/demo/layout",view)
        self.assertEqual({f["title"] for f in fs},{"Horizontal layout overflow","Rendered images failed to load"})
        self.assertEqual(fs[0]["device"],"Mobile")
        self.assertEqual(findings(self.base,result("Mobile")),[])
        desktop=result("Desktop",{"layout":{**layout,"overflow_px":0,"broken_image_count":0}})
        self.assertEqual(findings(self.base,desktop),[])
    def test_responsive_fallback_not_a_pass(self):
        with patch("playwright.sync_api.sync_playwright",side_effect=RuntimeError("missing browser")):
            d=decorate(audit(self.base+"/demo/layout",browser=True,responsive=True))
        self.assertEqual(len(d["pages"][0]["viewports"]),3)
        self.assertTrue(all(v["status"]=="Not checked" for v in d["pages"][0]["viewports"]))
        self.assertEqual(d["workflow"][2]["status"],"Unavailable")
    def test_structured_ai_filters_unobserved_checks(self):
        summary,suggestions=model_advice('{"summary":"Review","suggestions":[{"check":"Broken link","verification":"Retest"},{"check":"Invented issue","verification":"Ignore"}]}',{"Broken link":1})
        self.assertEqual(summary,"Review");self.assertEqual(len(suggestions),1)
    def test_new_exports(self):
        from openpyxl import load_workbook
        d=History().save(self.scan())
        d["pages"][0]["viewports"]=[result("Mobile")]
        content,_,_=export_report(d,"xlsx");book=load_workbook(io.BytesIO(content))
        self.assertTrue({"QA test cases","Viewports","Regression"}.issubset(book.sheetnames))
        self.assertIn(b"QA test cases",export_report(d,"html")[0])
        self.assertTrue(export_report(d,"pdf")[0].startswith(b"%PDF"))
        self.assertTrue(all(c["expected"] and c["actual"] and len(c["steps"])>=3 for c in d["test_cases"]))
    @unittest.skipUnless(os.getenv("TEST_BROWSER"),"Set TEST_BROWSER=1 with installed Chromium")
    def test_actual_responsive_fixture(self):
        d=decorate(audit(self.base+"/demo/layout",browser=True,responsive=True))
        views=d["pages"][0]["viewports"]
        self.assertTrue(all(v["status"]=="Checked" for v in views),views)
        self.assertTrue(all(v["screenshot"] for v in views))
        overflow={f["device"] for f in d["findings"] if f["title"]=="Horizontal layout overflow"}
        self.assertEqual(overflow,{"Tablet","Mobile"})
        self.assertIn("Rendered images failed to load",{f["title"] for f in d["findings"]})
