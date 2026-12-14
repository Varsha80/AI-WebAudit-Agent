"""Readable, offline PDF audit report. No web requests, even for evidence."""
import io, html
from collections import Counter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, Table, TableStyle, PageBreak, KeepTogether
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pathlib import Path
FONTDIR=Path(__file__).parent/"fonts"
pdfmetrics.registerFont(TTFont("AuditSans",str(FONTDIR/"DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("AuditSans-Bold",str(FONTDIR/"DejaVuSans-Bold.ttf")))
from recommendations import remediation
from ai_review import display_summary

NAVY="#17354A"; TEAL="#087F75"; MUTED="#506578"; LIGHT="#EDF4F7"; INK="#172B3B"
SEVERITY={"High":"#BC3B40","Medium":"#9D650D","Low":"#157F70"}
W=487.27
def color(x):return colors.HexColor(x)
def styles():
    base={"fontName":"AuditSans","fontSize":9,"leading":12,"textColor":color(INK),"splitLongWords":True,"spaceAfter":3}
    return {
        "body":ParagraphStyle("body",**base),
        "small":ParagraphStyle("small",**{**base,"fontSize":8,"leading":11,"spaceAfter":2}),
        "label":ParagraphStyle("label",**{**base,"fontSize":8,"leading":11,"fontName":"AuditSans-Bold","textColor":color(MUTED)}),
        "title":ParagraphStyle("title",**{**base,"fontSize":30,"leading":34,"fontName":"AuditSans-Bold","textColor":color(NAVY),"spaceAfter":8}),
        "section":ParagraphStyle("section",**{**base,"fontSize":17,"leading":21,"fontName":"AuditSans-Bold","textColor":color(NAVY),"spaceBefore":12,"spaceAfter":8,"keepWithNext":True}),
        "issue":ParagraphStyle("issue",**{**base,"fontSize":11,"leading":15,"fontName":"AuditSans-Bold","spaceBefore":8,"keepWithNext":True}),
        "head":ParagraphStyle("head",**{**base,"fontSize":8,"leading":10,"fontName":"AuditSans-Bold","textColor":colors.white}),
        "number":ParagraphStyle("number",**{**base,"fontSize":22,"leading":27,"fontName":"AuditSans-Bold","textColor":color(TEAL)}),
    }

def evidence_lines(e):
    if not isinstance(e,dict):return [str(e)]
    if "occurrences" in e:
        return ["Duplicate ID: "+str(e.get("id",""))]+[f"Line {x.get('line','?')}: {x.get('element','')}" for x in e["occurrences"]]
    if "element" in e and "line" not in e:
        return ["Element: "+str(e["element"])]+[f"{k.replace('_',' ').capitalize()}: {v}" for k,v in e.items() if k!="element"]
    if "source" in e:
        return [f"Source: {e['source']}",f"Anchor: {e.get('anchor','(no text)')} | HTML line: {e.get('line','?')}"]
    if "message" in e:return ["Error: "+str(e["message"])]+(["Stack: "+str(e["stack"])] if e.get("stack") else [])
    if "blocked_request_types" in e:return ["Restricted request counts: "+", ".join(f"{k}: {v}" for k,v in e["blocked_request_types"].items())]
    if "heading" in e:return [f"Line {e.get('line','?')}: {e['heading']}"]
    if "element" in e:return [f"Line {e.get('line','?')}: {e['element']}"]
    return [f"{k.replace('_',' ').capitalize()}: {v}" for k,v in e.items()]

def render_pdf(data):
    st=styles()
    def p(t,kind="body"):
        return Paragraph(html.escape(str(t if t is not None else "—")).replace("\n","<br/>"), st[kind])
    def tbl(head,content,widths):
        rows=[[p(x,"head") for x in head]]+[[p(x,"small") for x in row] for row in content]
        t=LongTable(rows,colWidths=[x*W/sum(widths) for x in widths],repeatRows=1,hAlign="LEFT",splitByRow=1)
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),color(NAVY)),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,color(LIGHT)]),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),7),("RIGHTPADDING",(0,0),(-1,-1),7),("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),5),("LINEBELOW",(0,0),(-1,-1),0.35,color("#D9E5EA"))]))
        return t
    def frame(canvas,doc):
        width,height=A4;canvas.saveState();canvas.setFillColor(color(NAVY));canvas.rect(0,height-8,width,8,fill=1,stroke=0)
        canvas.setFont("AuditSans-Bold",9);canvas.drawString(48,height-33,"WEBAUDIT LAB  /  V"+str(data.get("version","3.1")))
        canvas.setFillColor(color(MUTED));canvas.setFont("AuditSans",8);canvas.drawRightString(width-48,height-33,"WEBSITE QUALITY ASSURANCE")
        canvas.setStrokeColor(color("#D9E5EA"));canvas.line(48,42,width-48,42);canvas.setFont("AuditSans",8);canvas.drawString(48,27,"Read-only audit | Heuristic observations | Varsha S.");canvas.drawRightString(width-48,27,f"Page {doc.page}");canvas.restoreState()
    findings=sorted(data["findings"],key=lambda f:{"High":0,"Medium":1,"Low":2}.get(f["severity"],3));counts=Counter(f["severity"] for f in findings)
    links=data["links"]; broken=sum(l["state"]=="Broken" for l in links); review=sum(l["state"]=="Review" for l in links)
    story=[p("AUDIT SUMMARY","label"),p("Website quality report","title"),p(data["url"]),p("Read-only inspection of the selected pages. Findings are observations, not a full accessibility or security certification."),Spacer(1,12)]
    cards=Table([[p(n,"number") for n in (len(data["pages"]),len(findings),len(links),broken)],[p(x,"label") for x in ("Pages audited","Total findings","Links checked","Broken links")]],colWidths=[W/4]*4)
    cards.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),color(LIGHT)),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),12),("TOPPADDING",(0,0),(-1,0),10),("BOTTOMPADDING",(0,1),(-1,1),10)]))
    story.extend([cards,p("Severity overview","section")])
    chart=Drawing(W,54)
    current=0
    chart.add(Rect(0,28,W,13,fillColor=color(LIGHT),strokeColor=None))
    for sev in ("High","Medium","Low"):
        v=counts[sev]; w=W*v/max(1,len(findings))
        if w:chart.add(Rect(current,28,w,13,fillColor=color(SEVERITY[sev]),strokeColor=None));current+=w
    for i,sev in enumerate(("High","Medium","Low")):
        x=i*W/3;chart.add(Rect(x,6,9,9,fillColor=color(SEVERITY[sev]),strokeColor=None));chart.add(String(x+14,6,f"{sev}: {counts[sev]}",fontName="AuditSans-Bold",fontSize=9,fillColor=color(INK)))
    story.extend([chart,p(f"Link verification: {len(links)-broken-review} OK, {broken} broken, {review} need review."),p("Page performance","section")])
    def ms(v):return "—" if v is None else f"{v/1000:.2f} s"
    story.append(tbl(["Page","HTTP","Response","TTFB","DOM ready","Load"],[[x["url"],x["status"],ms(x["latency"]),ms(x["performance"].get("ttfb_ms")),ms(x["performance"].get("dom_content_loaded_ms")),ms(x["performance"].get("load_ms"))] for x in data["pages"]],[209,43,66,60,61,60]))
    story.append(p("HTTP response and browser timings are separate single-run measurements, not Core Web Vitals.","small"))
    story.append(p("Priority actions","section"))
    seen=set()
    for f in findings:
        if f["title"] not in seen and len(seen)<3:
            seen.add(f["title"])
            story.append(p(f"{f['severity']} | {f['title']}: {f.get('recommendation') or remediation(f['title'])}"))
    if not seen:story.append(p("No issues detected by the selected checks. Repeat the audit as needed."))
    story.extend([PageBreak(),p("Findings and evidence","section"),p("HTML lines refer to the inspected document, not necessarily source file locations.","small")])
    for index,f in enumerate(findings,1):
        sev=f["severity"];heading=Paragraph(f'<font color="{SEVERITY.get(sev,MUTED)}">{html.escape(sev.upper())}</font> &nbsp; {index:02d} &nbsp; {html.escape(f["title"])}',st["issue"])
        story.append(KeepTogether([heading,p(f["page"],"small"),p(f["detail"]),p("RECOMMENDED ACTION","label"),p(f.get("recommendation") or remediation(f["title"]))]))
        if f.get("evidence"):
            lines=[line for item in f["evidence"] for line in evidence_lines(item)]
            if lines:
                story.append(KeepTogether([p("EVIDENCE","label"),p(lines[0],"small")]))
                story.extend(p(line,"small") for line in lines[1:])
        story.append(Spacer(1,8))
    if not findings:story.append(p("No findings recorded."))
    story.extend([p("Link verification","section"),p("All unique checked destinations are listed. Broken/review link sources appear under findings. Full source references for all links remain in JSON, HTML and Excel exports.","small")])
    story.append(tbl(["Destination","HTTP","Result","Time","Method","Refs"],[[l["url"],l["status"] or "Error",l["state"],ms(l["ms"]),l.get("method",""),len(l.get("sources",[]))] for l in links],[248,42,60,52,59,40]))
    if any(page.get("viewports") for page in data["pages"]):
        story.extend([p("Responsive viewport checks","section"),p("Measured viewport widths and visible failed-image counts; no claim of visual correctness.","small")])
        story.append(tbl(["Page","Viewport","Status","Overflow","Failed images"],[[page["url"],f'{v["profile"]} {v["width"]} × {v["height"]}',v["status"],(v.get("layout") or {}).get("overflow_px"),(v.get("layout") or {}).get("broken_image_count")] for page in data["pages"] for v in page.get("viewports",[])],[190,110,76,55,60]))
    if data.get("regression"):
        reg=data["regression"]
        story.extend([p("Regression comparison","section"),p("Baseline: "+str(reg.get("baseline_at") or "First saved scan")),p(reg["note"],"small"),p(" | ".join(f"{k}: {v}" for k,v in reg["counts"].items()))])
        if reg["items"]: story.append(tbl(["ID / issue","Status","Page / viewport"],[[r["id"]+" · "+r["title"],r["status"],r["page"]+" "+r["device"]] for r in reg["items"]],[170,100,217]))
    if data.get("test_cases"):
        story.extend([p("QA verification cases","section"),p("Generated from measured findings. Manual confirmation is required.","small")])
        for c in data["test_cases"]:
            case=[p(c["id"]+" | "+c["severity"]+" | "+c["title"],"issue"),p(c["page"]+" "+c["device"],"small"),p("Expected: "+c["expected"]),p("Observed: "+c["actual"])]
            case.extend(p(f"{i}. {step}","small") for i,step in enumerate(c["steps"],1))
            story.append(KeepTogether(case))
    analysis=display_summary(data)
    story.extend([p("Analysis and recommendations","section"),p(analysis.get("mode","Local rule-based summary"),"label")])
    if analysis.get("model") or analysis.get("elapsed_seconds") is not None:
        metadata=[]
        if analysis.get("model"): metadata.append("Model: "+str(analysis["model"]))
        if analysis.get("elapsed_seconds") is not None: metadata.append(f"AI request time: {analysis['elapsed_seconds']:.2f} s")
        if analysis.get("status"): metadata.append("Status: "+analysis["status"])
        story.append(p("  |  ".join(metadata),"small"))
    for line in analysis.get("overview",analysis.get("text","")).splitlines():
        if line:story.append(p(line))
    if analysis.get("note"):story.append(p(analysis["note"],"small"))
    if analysis.get("suggestions"):
        story.append(p("Prioritized verification","section"))
        story.append(p("Priority is derived from measured audit severity. AI advice is optional; Rules identifies the deterministic fallback.","small"))
        story.append(tbl(["Severity","Check","Verification action","Source"],[[r.get("severity","—"),r["check"],r["verification"],r.get("source","AI")] for r in analysis["suggestions"]],[60,130,250,47]))
    story.append(p("Limitations","section"))
    story.append(p("Browser request restrictions can cause network errors. Verify in an ordinary browser before reporting those issues as confirmed defects. No forms were submitted; scope is limited to selected pages and link budget.","small"))
    if data.get("scope"):
        sc=data["scope"];story.append(p(f"Configured scope: {sc.get('max_pages','?')} pages, {sc.get('max_links','?')} links. Unique skipped destinations: {data.get('skipped',0)}.","small"))
    stream=io.BytesIO()
    SimpleDocTemplate(stream,pagesize=A4,leftMargin=48,rightMargin=48,topMargin=54,bottomMargin=53,title="Website Quality Report | WebAudit Lab",author="Varsha S.").build(story,onFirstPage=frame,onLaterPages=frame)
    return stream.getvalue()
