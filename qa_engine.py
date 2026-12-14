"""Evidence-backed defect tickets, test plans and conservative scan comparison."""
import hashlib
import json
from collections import Counter

def fingerprint(f):
    title=f["title"]
    if title in ("Broken link","Link requires review"):
        identity=["link",f.get("destination") or f["detail"].split(": ",1)[-1],title]
    else:
        message=next((e.get("message","") for e in f.get("evidence",[]) if isinstance(e,dict) and "message" in e),"")
        identity=[f["page"],title,f.get("device",""),message]
    return hashlib.sha256(json.dumps(identity,ensure_ascii=False).encode()).hexdigest()[:20]

EXPECTED={
    "Broken link":"The destination is available and returns a successful response.",
    "Link requires review":"The destination is reachable under intended access conditions.",
    "Horizontal layout overflow":"Content fits the selected viewport without unintended page-level horizontal scrolling.",
    "Rendered images failed to load":"Visible images load and render under normal browsing conditions.",
    "Browser JavaScript errors":"No uncaught JavaScript errors occur on initial page load.",
    "Browser network error (review)":"Required requests succeed in a normal browser.",
    "Missing page title":"The document has a meaningful title.",
    "Missing document language":"The HTML element declares the appropriate language.",
    "Missing H1":"A meaningful primary heading is present.",
    "Multiple H1 headings":"The heading outline is coherent.",
    "Missing meta description":"A concise relevant meta description is present.",
    "Missing responsive viewport":"The document declares an appropriate viewport.",
    "Images without alt attributes":"Images have appropriate alternative text attributes.",
    "Potential unlabeled form controls":"Interactive form controls have accessible names.",
    "Duplicate HTML IDs":"HTML identifiers are unique.",
    "HTTP connection":"Production content is available over HTTPS."
}

def ticket(f):
    title=f["title"]; fid=fingerprint(f)
    steps=[f"Open {f['page']} in a normal browser with permission."]
    if f.get("device"):
        steps.append(f"Use the {f['device'].lower()} viewport shown in the audit.")
    if title in ("Broken link","Link requires review"):
        steps.append("Locate the recorded source anchor and open the destination; verify status and access.")
    elif title in ("Browser JavaScript errors","Browser network error (review)"):
        steps.append("Open DevTools Console and Network; reload the page and compare the recorded error.")
    elif f.get("device"):
        steps.append("Inspect the recorded layout or image evidence and reproduce without audit restrictions.")
    else:
        steps.append("Inspect the recorded markup or accessibility evidence using browser developer tools.")
    steps.append("Retest after the recommended correction; record actual versus expected behavior.")
    return {"id":"QA-"+fid[:10].upper(),"fingerprint":fid,"title":title,"severity":f["severity"],
            "page":f["page"],"device":f.get("device",""),"actual":f["detail"],
            "expected":EXPECTED.get(title,"The observed issue does not reproduce under normal intended conditions."),
            "steps":steps,"recommendation":f.get("recommendation",""),"verification":"Manual confirmation required"}

def decorate(data):
    for f in data["findings"]:
        f["fingerprint"]=fingerprint(f)
    unique={f["fingerprint"]:ticket(f) for f in data["findings"]}
    data["test_cases"]=sorted(unique.values(),key=lambda c:({"High":0,"Medium":1,"Low":2}.get(c["severity"],3),c["id"]))
    views=[v for p in data["pages"] for v in p.get("viewports",[])]
    checked=sum(v["status"]=="Checked" for v in views)
    data["workflow"]=[
        {"stage":"Discover & crawl","status":"Complete","detail":f"{len(data['pages'])} page(s) inspected within the configured scope"},
        {"stage":"Verify links","status":"Complete","detail":f"{len(data['links'])} unique destinations checked"},
        {"stage":"Viewport checks","status":("Complete" if checked==len(views) else "Partial" if checked else "Unavailable") if views else "Not requested","detail":f"{checked}/{len(views)} viewport probes completed"},
        {"stage":"Generate QA tickets","status":"Complete","detail":f"{len(unique)} evidence-based verification cases"},
    ]
    return data

def _coverage(f, report, baseline=None):
    """Can a previous finding be meaningfully rechecked in the current scan?"""
    if f["title"] in ("Broken link","Link requires review"):
        dest=f.get("destination") or f["detail"].split(": ",1)[-1]
        return any(l["url"]==dest and l["state"]=="OK" for l in report["links"])
    page=next((p for p in report["pages"] if p["url"]==f["page"]),None)
    if page is None: return False
    if f.get("device"):
        return any(v["profile"]==f["device"] and v["status"]=="Checked" for v in page.get("viewports",[]))
    old=next((p for p in (baseline or {}).get("pages",[]) if p["url"]==f["page"]),None)
    if old and old["render"]!=page["render"]: return False
    if f["title"].startswith("Browser "):
        # Network restrictions can alter observability. No automatic fix claim.
        return page["render"]=="Chromium" and not page.get("blocked_requests") and not page.get("browser_note")
    return True

def compare(current, previous=None):
    if previous is not None and current["scope"].get("target",current["url"])!=previous["scope"].get("target",previous["url"]):
        raise ValueError("Compare audits for the same exact target URL.")
    old={fingerprint(f):f for f in previous["findings"]} if previous else {}
    new={fingerprint(f):f for f in current["findings"]}
    rows=[]
    def add(f,status):
        rows.append({"id":"QA-"+fingerprint(f)[:10].upper(),"title":f["title"],"page":f["page"],"device":f.get("device",""),"severity":f["severity"],"status":status})
    for key,f in new.items(): add(f,"Recurring" if key in old else "Newly observed" if previous else "Baseline")
    for key,f in old.items():
        if key not in new: add(f,"No longer observed" if _coverage(f,current,previous) else "Not rechecked")
    counts=Counter(r["status"] for r in rows)
    return {"baseline_id":previous.get("audit_id") if previous else None,
            "baseline_at":previous.get("created_at") if previous else None,"counts":dict(counts),"items":rows,
            "note":"Newly observed does not prove newly introduced. No longer observed means the matching check was covered and did not reproduce, not confirmed fixed. Not rechecked means coverage or verification was insufficient."}
