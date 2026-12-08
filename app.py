"""Local-only dashboard; start with python app.py."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json
from audit import audit, report
from exports import export_report
ROOT=Path(__file__).parent
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path=="/": path=ROOT/"web/index.html"
        elif self.path=="/demo": path=ROOT/"demo/index.html"
        elif self.path=="/demo/about": path=ROOT/"demo/about.html"
        else: self.send_error(404); return
        content=path.read_bytes()
        self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(content))); self.end_headers(); self.wfile.write(content)
    def do_HEAD(self):
        status=200 if self.path in ("/","/demo","/demo/about") else 404
        self.send_response(status); self.send_header("Content-Type","text/html; charset=utf-8"); self.end_headers()
    def do_POST(self):
        if self.path not in ("/api/audit","/api/export"): self.send_error(404); return
        try:
            if self.headers.get("Origin") not in ("http://127.0.0.1:8765","http://localhost:8765",None): raise ValueError("Local dashboard requests only.")
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=(12_000_000 if self.path=="/api/export" else 4096): raise ValueError("Invalid request size.")
            body=json.loads(self.rfile.read(n))
            if self.path=="/api/export":
                content,mime,ext=export_report(body["report"],body["format"])
                self.send_response(200); self.send_header("Content-Type",mime); self.send_header("Content-Disposition",f'attachment; filename="webaudit-report.{ext}"'); self.send_header("Content-Length",str(len(content))); self.end_headers(); self.wfile.write(content); return
            if body.get("authorized") is not True: raise ValueError("Confirm authorization first.")
            result=audit(body["url"],browser=body.get("browser",True),max_links=body.get("max_links",15),max_pages=body.get("max_pages",1))
            result["summary"]=report(result,body.get("provider","gemini" if body.get("ai") else "rules"))
            self.reply(200,result)
        except Exception as e: self.reply(400,{"error":str(e)})
    def reply(self,status,data):
        content=json.dumps(data).encode()
        self.send_response(status); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(content))); self.end_headers(); self.wfile.write(content)
if __name__=="__main__":
    print("WebAudit Lab V2.2: http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()
