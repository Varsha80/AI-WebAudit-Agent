import unittest, json, io, os
from unittest.mock import patch, MagicMock
from audit import report, inspect_page
from exports import export_report
from recommendations import remediation
from pdf_report import evidence_lines

class MoreTests(unittest.TestCase):
    def setUp(self):
        self.data={"url":"https://example.test/","pages":[{"url":"https://example.test/","status":200,"latency":500,"performance":{},"title":"Sample","render":"HTML only"}],"findings":[{"severity":"High","title":"Broken link","detail":"HTTP 404","page":"https://example.test/","evidence":[{"source":"https://example.test/","anchor":"Missing","line":2}]}],"links":[]}
    def test_rules_no_network(self):
        with patch("audit.urlopen",side_effect=AssertionError("network")),patch("audit.build_opener",side_effect=AssertionError("network")):
            r=report(self.data,"rules")
        self.assertIn("no AI",r["mode"]);self.assertIn("restore/redirect",r["text"])
    def test_ollama_mock(self):
        with patch.dict(os.environ,{"OLLAMA_MODEL":"llama3.2:1b"}),patch("audit.build_opener") as op:
            op.return_value.open.return_value.__enter__.return_value=io.BytesIO(json.dumps({"done":True,"done_reason":"stop","response":json.dumps({"summary":"Review the broken link.","suggestions":[{"check":"Broken link","verification":"Verify link in browser."}]})}).encode())
            r=report(self.data,"ollama")
            self.assertEqual(r["mode"],"Ollama local AI")
            req=op.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,"http://127.0.0.1:11434/api/generate")
            payload=json.loads(req.data);self.assertFalse(payload["stream"]);self.assertNotIn("example.test",payload["prompt"])
    def test_ollama_unavailable_and_cloud_rejection(self):
        with patch.dict(os.environ,{"OLLAMA_MODEL":"llama3.2:1b"}),patch("audit.build_opener",side_effect=OSError):
            self.assertIn("unavailable",report(self.data,"ollama")["mode"])
        with patch.dict(os.environ,{"OLLAMA_MODEL":"remote:cloud"}),patch("audit.build_opener",side_effect=AssertionError("network")):
            r=report(self.data,"ollama");self.assertIn("unavailable",r["mode"])
    def test_blocked_fetch_not_confirmed_defect(self):
        fetched={"raw":b"<html lang='en'><title>Sample</title><h1>Hi</h1></html>","url":self.data["url"],"status":200,"ms":1}
        with patch("audit.render_page",return_value=(fetched["raw"].decode(),self.data["url"],None,[{"message":"Failed to fetch","stack":"TypeError"}],{},"",200,{"fetch":1})):
            r=inspect_page(self.data["url"],fetched,browser=object())
        f=next(f for f in r["findings"] if f["title"]=="Browser network error (review)")
        self.assertEqual(f["severity"],"Medium");self.assertIn("audit restrictions",f["recommendation"].lower())
    def test_evidence_as_readable_text(self):
        self.assertEqual(evidence_lines({"source":"URL","anchor":"Menu","line":2}),["Source: URL","Anchor: Menu | HTML line: 2"])
        self.data["summary"]=report(self.data,"rules")
        pdf,_,_=export_report(self.data,"pdf");self.assertTrue(pdf.startswith(b"%PDF"))
