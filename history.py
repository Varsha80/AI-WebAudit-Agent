"""Optional local SQLite storage. Keeps the latest 20 audits; no telemetry."""
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from qa_engine import compare
from ai_review import display_summary

DEFAULT_DB=Path(__file__).parent/"data"/"audits.sqlite3"
LIMIT=20

class History:
    def __init__(self,path=None):
        self.path=Path(path or os.getenv("WEBAUDIT_DB") or DEFAULT_DB)
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=30)
        db.row_factory=sqlite3.Row
        db.execute("CREATE TABLE IF NOT EXISTS audits (id TEXT PRIMARY KEY, target TEXT NOT NULL, created TEXT NOT NULL, payload TEXT NOT NULL, findings INTEGER NOT NULL, pages INTEGER NOT NULL)")
        return db
    def save(self, report):
        db=self.connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                target=report["scope"].get("target",report["url"])
                previous=db.execute("SELECT payload FROM audits WHERE target=? ORDER BY created DESC,id DESC LIMIT 1",(target,)).fetchone()
                report["audit_id"]=uuid.uuid4().hex
                report["created_at"]=datetime.now(timezone.utc).isoformat()
                report["regression"]=compare(report,json.loads(previous["payload"]) if previous else None)
                db.execute("INSERT INTO audits VALUES(?,?,?,?,?,?)",(report["audit_id"],target,report["created_at"],json.dumps(report,ensure_ascii=False),len(report["findings"]),len(report["pages"])))
                db.execute("DELETE FROM audits WHERE id IN (SELECT id FROM audits ORDER BY created DESC,id DESC LIMIT -1 OFFSET ?)",(LIMIT,))
            return report
        finally: db.close()
    def list(self):
        db=self.connect()
        try: return [dict(r) for r in db.execute("SELECT id,target,created,findings,pages FROM audits ORDER BY created DESC,id DESC LIMIT ?",(LIMIT,))]
        finally: db.close()
    def get(self, audit_id):
        db=self.connect()
        try:
            row=db.execute("SELECT payload FROM audits WHERE id=?",(audit_id,)).fetchone()
            if not row: return None
            data=json.loads(row["payload"]);data["summary"]=display_summary(data)
            return data
        finally: db.close()
    def delete(self, audit_id):
        db=self.connect()
        try:
            with db:
                return bool(db.execute("DELETE FROM audits WHERE id=?",(audit_id,)).rowcount)
        finally: db.close()
