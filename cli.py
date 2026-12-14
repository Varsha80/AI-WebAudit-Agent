"""Headless automation entry point; no dashboard or paid API required."""
import argparse
import json
from pathlib import Path
from audit import audit,report
from qa_engine import decorate
from history import History
from exports import export_report

def main():
    parser=argparse.ArgumentParser(description="WebAudit Lab V3.1 | authorized read-only QA")
    parser.add_argument("url")
    parser.add_argument("--authorized",action="store_true",required=True,help="Confirm permission to test target.")
    parser.add_argument("--pages",type=int,default=1)
    parser.add_argument("--links",type=int,default=15)
    parser.add_argument("--static",action="store_true",help="Skip Chromium.")
    parser.add_argument("--responsive",action="store_true",help="Run desktop/tablet/mobile checks.")
    parser.add_argument("--provider",choices=["rules","ollama","gemini"],default="rules")
    parser.add_argument("--save-history",action="store_true")
    parser.add_argument("--output",type=Path,default=Path("reports"))
    args=parser.parse_args()
    if args.static and args.responsive: parser.error("--responsive requires Chromium")
    try:
        data=decorate(audit(args.url,browser=not args.static,responsive=args.responsive,max_pages=args.pages,max_links=args.links))
        data["summary"]=report(data,args.provider)
        if args.save_history: History().save(data)
        args.output.mkdir(parents=True,exist_ok=True)
        # Exclusive unique run directory, so earlier reports are preserved.
        import tempfile
        directory=Path(tempfile.mkdtemp(prefix="audit-",dir=args.output))
        (directory/"report.json").write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf-8")
        for fmt in ("pdf","html","xlsx"):
            content,_,ext=export_report(data,fmt)
            (directory/f"report.{ext}").write_bytes(content)
        print(json.dumps({"output":str(directory),"pages":len(data["pages"]),"findings":len(data["findings"]),"workflow":data["workflow"],"history_saved":bool(data.get("audit_id"))},ensure_ascii=False))
    except Exception as exc:
        parser.exit(1,f"Audit failed: {exc}\n")
if __name__=="__main__":main()
