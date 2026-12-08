import unittest, threading
from http.server import ThreadingHTTPServer
from app import Handler
from audit import audit, report, validate_url
class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.url=f"http://127.0.0.1:{cls.server.server_port}/demo"
    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close()
    def test_detects_fixture(self):
        r=audit(self.url,browser=False)
        self.assertEqual(r["status"],200)
        self.assertEqual(len(r["links"]),2)
        self.assertEqual(sum(l["state"]=="Broken" for l in r["links"]),1)
        titles={x["title"] for x in r["findings"]}
        self.assertTrue({"Missing document language","Images without alt attributes","Potential unlabeled form controls","Broken link"}<=titles)
    def test_reject_bad_url(self):
        for url in ("file:///etc/passwd","https://user:pass@example.com","javascript:alert(1)"):
            with self.assertRaises(ValueError): validate_url(url)
    def test_report(self):
        from unittest.mock import patch
        with patch.dict("os.environ",{"GEMINI_API_KEY":"","GEMINI_MODEL":""}):
            self.assertEqual(report(audit(self.url,False))["mode"],"Local summary")
if __name__=="__main__": unittest.main()
