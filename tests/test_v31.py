"""Regression tests for the V3.0 truncated model-response defect."""
import io, json, os, unittest, copy
from unittest.mock import patch
from openpyxl import load_workbook
from audit import report
from ai_review import request_spec, display_summary, MAX_OUTPUT_TOKENS
from exports import export_report
from pdf_report import evidence_lines

class AIReviewTests(unittest.TestCase):
    def setUp(self):
        self.data={"version":"3.1","url":"https://example.test/","title":"Fixture","pages":[{"url":"https://example.test/","title":"Fixture","status":200,"latency":10,"performance":{},"render":"HTML only"}],"findings":[],"links":[]}
        for severity,title in [("Low","Multiple H1 headings"),("Medium","Horizontal layout overflow"),("High","Broken link"),("Medium","Duplicate HTML IDs")]:
            self.data["findings"].append({"severity":severity,"title":title,"detail":"Observed fixture condition","page":self.data["url"],"evidence":[]})
    def response(self,text,done=True,reason="stop"):
        with patch.dict(os.environ,{"OLLAMA_MODEL":"qwen2.5:1.5b"}),patch("audit.build_opener") as op:
            op.return_value.open.return_value.__enter__.return_value=io.BytesIO(json.dumps({"done":done,"done_reason":reason,"response":text}).encode())
            result=report(self.data,"ollama")
            return result,json.loads(op.return_value.open.call_args.args[0].data)
    def valid(self):
        return json.dumps({"summary":"Review the measured issues before retesting.","suggestions":[{"check":"Multiple H1 headings","verification":"Inspect document outline."},{"check":"Broken link","verification":"Verify destination in browser."},{"check":"Horizontal layout overflow","verification":"Check viewport and container width."},{"check":"Duplicate HTML IDs","verification":"Review duplicate identifiers."}]})
    def test_complete_valid_ai_and_measured_priority(self):
        result,payload=self.response(self.valid())
        self.assertEqual(result["status"],"complete")
        self.assertEqual(result["mode"],"Ollama local AI")
        self.assertEqual(result["model"],"qwen2.5:1.5b")
        self.assertGreaterEqual(result["elapsed_seconds"],0)
        self.assertEqual(result["suggestions"][0]["check"],"Broken link")
        self.assertEqual(result["suggestions"][0]["severity"],"High")
        self.assertTrue(all(s["source"]=="AI" for s in result["suggestions"]))
        self.assertEqual(payload["format"]["type"],"object")
        self.assertEqual(payload["options"]["num_predict"],MAX_OUTPUT_TOKENS)
        self.assertNotIn("example.test",payload["prompt"])
        self.assertNotIn("Observed fixture",payload["prompt"])
    def test_truncated_json_never_displayed(self):
        raw='{"summary":"Review the measured issues.","suggestions":[{"check":"Broken link","verification":"Check the'
        for reason in ("length","stop"):
            result,_=self.response(raw,reason=reason)
            self.assertEqual(result["status"],"fallback")
            self.assertNotIn(raw,result["text"])
            self.assertTrue(all(s["source"]=="Rules" for s in result["suggestions"]))
            self.assertEqual(len(result["suggestions"]),4)
    def test_incomplete_generation_even_if_parseable(self):
        result,_=self.response(self.valid(),done=False)
        self.assertEqual(result["status"],"fallback")
    def test_partial_suggestions_and_hallucinations(self):
        output=json.dumps({"summary":"Review measured link issue.","suggestions":[{"check":"Broken link","verification":"Check destination."},{"check":"Broken link","verification":"Duplicate suggestion."},{"check":"Invented issue","verification":"Fake."},{"check":["Bad"],"verification":"Invalid."},{"check":"Horizontal layout overflow","verification":""}]})
        result,_=self.response(output)
        self.assertEqual(result["status"],"partial")
        self.assertEqual(len(result["suggestions"]),4)
        self.assertEqual(sum(s["source"]=="AI" for s in result["suggestions"]),1)
        self.assertNotIn("Invented issue",json.dumps(result))
    def test_non_json_output_falls_back(self):
        for raw in ("Here advice", '{"summary":"OK","suggestions":null}', '{"summary":"OK","suggestions":[]}'):
            result,_=self.response(raw)
            self.assertEqual(result["status"],"fallback")
    def test_no_findings_skips_model(self):
        with patch("audit.build_opener",side_effect=AssertionError("no network")):
            result=report({**self.data,"findings":[]},"ollama")
        self.assertEqual(result["status"],"skipped")
    def test_cap_ai_checks_but_rules_cover_all(self):
        extra=[{"severity":"Low","title":f"Check {i}","detail":"Fixture","page":self.data["url"]} for i in range(10)]
        self.data["findings"]+=extra
        _,_,allowed=request_spec(self.data)
        self.assertEqual(len(allowed),6)
        self.assertEqual(allowed[0],"Broken link")
        result,_=self.response(self.valid())
        self.assertEqual(len(result["suggestions"]),14)
        self.assertEqual(result["status"],"partial")
    def test_old_saved_invalid_json_is_not_exported(self):
        self.data["summary"]={"mode":"Ollama local AI","text":'{"summary":"cut off','model':"qwen2.5:1.5b"}
        normalized=display_summary(self.data)
        self.assertEqual(normalized["status"],"fallback")
        self.assertNotIn("cut off",normalized["text"])
        self.assertEqual(self.data["summary"]["text"],'{"summary":"cut off')
        html=export_report(self.data,"html")[0]
        self.assertNotIn(b"cut off",html)
        self.assertIn(b"Verification advice",html)
    def test_exports_ai_metadata_and_advice(self):
        self.data["summary"],_=self.response(self.valid())
        html=export_report(self.data,"html")[0]
        self.assertIn(b"qwen2.5:1.5b",html)
        self.assertIn(b"Verify destination in browser.",html)
        book=load_workbook(io.BytesIO(export_report(self.data,"xlsx")[0]))
        self.assertEqual(book["Verification advice"]["A2"].value,"High")
        self.assertEqual(book["Verification advice"]["E2"].value,"AI")
        self.assertTrue(export_report(self.data,"pdf")[0].startswith(b"%PDF"))
    def test_viewport_evidence_no_fake_html_line(self):
        self.assertEqual(evidence_lines({"element":"div.card","right":426,"width":420}),["Element: div.card","Right: 426","Width: 420"])
