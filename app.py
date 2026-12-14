"""Local-only dashboard. Start with python app.py."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json
import sqlite3
from urllib.parse import urlsplit,parse_qs
from audit import audit, report
from exports import export_report
from qa_engine import decorate, compare
from history import History
ROOT=Path(__file__).parent
DEMO={"/": "web/index.html","/demo":"demo/index.html","/demo/about":"demo/about.html","/demo/layout":"demo/layout.html"}
class Handler(BaseHTTPRequestHandler):
    def local(self):
        allowed={f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
        if self.headers.get("Host") not in allowed: raise ValueError("Local dashboard requests only.")
        origin=self.headers.get("Origin")
        if origin is not None and origin not in {"http://"+h for h in allowed}: raise ValueError("Local dashboard requests only.")
        if self.headers.get("Sec-Fetch-Site")=="cross-site": raise ValueError("Cross-site API requests are not allowed.")
    def do_GET(self):
        path=urlsplit(self.path).path
        if path in ("/api/history","/api/history/detail"):
            try:
                self.local()
                if path=="/api/history": self.reply(200,{"audits":History().list()}); return
                ident=parse_qs(urlsplit(self.path).query).get("id",[""])[0]
                item=History().get(ident)
                self.reply(200,item) if item else self.reply(404,{"error":"Audit not found."})
            except Exception as exc: self.reply(400,{"error":str(exc)})
            return
        if path not in DEMO: self.send_error(404); return
        content=(ROOT/DEMO[path]).read_bytes()
        self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(content))); self.end_headers(); self.wfile.write(content)
    def do_HEAD(self):
        status=200 if urlsplit(self.path).path in DEMO else 404
        self.send_response(status); self.send_header("Content-Type","text/html; charset=utf-8"); self.end_headers()
    def do_POST(self):
        if self.path not in ("/api/audit","/api/export","/api/history/delete","/api/compare"): self.send_error(404); return
        try:
            self.local()
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=(24_000_000 if self.path=="/api/export" else 4096): raise ValueError("Invalid request size.")
            body=json.loads(self.rfile.read(n))
            if self.path=="/api/export":
                content,mime,ext=export_report(body["report"],body["format"])
                self.send_response(200); self.send_header("Content-Type",mime); self.send_header("Content-Disposition",f'attachment; filename="webaudit-report.{ext}"'); self.send_header("Content-Length",str(len(content))); self.end_headers(); self.wfile.write(content); return
            if self.path=="/api/history/delete":
                self.reply(200,{"deleted":History().delete(body["id"])});return
            if self.path=="/api/compare":
                h=History();cur=h.get(body["current"]);prev=h.get(body["baseline"])
                if not cur or not prev: raise ValueError("Both saved audits must exist.")
                if prev["created_at"]>=cur["created_at"]: raise ValueError("Select an earlier baseline.")
                self.reply(200,compare(cur,prev));return
            if body.get("authorized") is not True: raise ValueError("Confirm authorization first.")
            provider=body.get("provider","gemini" if body.get("ai") else "rules")
            if provider not in ("rules","ollama","gemini"): raise ValueError("Unknown analysis provider.")
            save=body.get("save_history",False)
            if type(save)!=bool: raise ValueError("Invalid history option.")
            result=decorate(audit(body["url"],browser=body.get("browser",True),max_links=body.get("max_links",15),max_pages=body.get("max_pages",1),responsive=body.get("responsive",False)))
            result["summary"]=report(result,provider)
            if save:
                try: History().save(result)
                except (OSError, sqlite3.Error) as exc:
                    for key in ("audit_id","created_at","regression"): result.pop(key,None)
                    result["history_note"]="History could not be saved: "+str(exc)
            self.reply(200,result)
        except Exception as e: self.reply(400,{"error":str(e)})
    def reply(self,status,data):
        content=json.dumps(data).encode()
        self.send_response(status); self.send_header("Content-Type","application/json"); self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff"); self.send_header("Content-Length",str(len(content))); self.end_headers(); self.wfile.write(content)
if __name__=="__main__":
    print("WebAudit Lab V3.1: http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()
