import unittest, threading, io, os, json
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.request import Request,urlopen
from app import Handler
from audit import audit, report, Page, safe_link
from exports import export_report

class V2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.url=f"http://127.0.0.1:{cls.server.server_port}/demo"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close()
    def test_crawl_and_evidence(self):
        r=audit(self.url,False,max_links=10,max_pages=2)
        self.assertEqual(len(r["pages"]),2)
        self.assertEqual(r["version"],"2.1")
        broken=next(l for l in r["links"] if l["state"]=="Broken")
        self.assertEqual(broken["method"],"GET")
        self.assertEqual(broken["sources"][0]["anchor"],"Missing page")
        self.assertEqual(broken["sources"][0]["source"],self.url)
        self.assertTrue(any(f["evidence"] for f in r["findings"] if "form" in f["title"]))
    def test_limits(self):
        r=audit(self.url,False,max_links=1,max_pages=1)
        self.assertEqual(len(r["links"]),1)
        self.assertGreaterEqual(r["skipped"],1)
        for args in ({"max_links":101},{"max_pages":0},{"max_pages":True}):
            with self.assertRaises(ValueError):audit(self.url,False,**args)
    def test_action_filter(self):
        self.assertFalse(safe_link(self.url+"/logout"))
        self.assertFalse(safe_link(self.url+"?action=delete"))
        self.assertTrue(safe_link(self.url+"?page_id=2409"))
    def test_labels_parser(self):
        p=Page();p.feed('<label>Email <input name="email"></label><div id="dup"></div><span id="dup"></span>')
        self.assertTrue(p.inputs[0]["wrapped"])
        self.assertEqual(len(p.ids["dup"]),2)
    def test_exports(self):
        from openpyxl import load_workbook
        r=audit(self.url,False,max_pages=2)
        r["summary"]=report(r)
        r["pages"][0]["title"]="=1+1"
        pdf,_,_=export_report(r,"pdf");self.assertTrue(pdf.startswith(b"%PDF"))
        xlsx,_,_=export_report(r,"xlsx");wb=load_workbook(io.BytesIO(xlsx));self.assertEqual(wb["Pages"]["B2"].data_type,"s")
        ht,_,_=export_report(r,"html");self.assertIn(b"Findings",ht);self.assertIn(b"Link",ht)
        self.assertIn(b"&lt;input",ht)
    def test_browser(self):
        if not os.getenv("TEST_BROWSER"):self.skipTest("Set TEST_BROWSER=1 for the Chromium integration test.")
        r=audit(self.url,True,max_pages=2)
        self.assertEqual(r["render"],"Chromium",r["browser_note"])
        self.assertTrue(r["screenshot"]);self.assertIn("ttfb_ms",r["performance"])
    def test_api_authorization(self):
        from urllib.error import HTTPError
        req=Request(self.url.rsplit("/",1)[0]+"/api/audit",data=json.dumps({"url":self.url,"authorized":False}).encode(),headers={"Content-Type":"application/json"})
        with self.assertRaises(HTTPError) as cm:urlopen(req)
        self.assertEqual(cm.exception.code,400)
