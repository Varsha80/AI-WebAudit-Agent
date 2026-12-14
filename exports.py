"""Offline report generation; untrusted website evidence is rendered as text."""
import io, json, html
from recommendations import remediation
from ai_review import display_summary

def rows(data):
    findings=[["Severity","Finding","Page","Detail","Evidence","Recommended action"]]+[[f["severity"],f["title"],f["page"],f["detail"],json.dumps(f.get("evidence",[]),ensure_ascii=False),f.get("recommendation") or remediation(f["title"])] for f in data["findings"]]
    links=[["URL","HTTP","Result","Time (ms)","Method","Sources"]]+[[l["url"],l["status"],l["state"],l["ms"],l["method"],json.dumps(l["sources"],ensure_ascii=False)] for l in data["links"]]
    pages=[["Page","Title","HTTP","HTTP response (ms)","TTFB (ms)","DOM ready (ms)","Load (ms)","Render"]]+[[p["url"],p["title"],p["status"],p["latency"],p["performance"].get("ttfb_ms"),p["performance"].get("dom_content_loaded_ms"),p["performance"].get("load_ms"),p["render"]] for p in data["pages"]]
    tables={"Pages":pages,"Findings":findings,"Links":links}
    if "test_cases" in data:
        tables["QA test cases"]=[["ID","Finding","Severity","Page","Viewport","Expected","Observed","Reproduction steps","Recommendation","Verification"]]+[[c["id"],c["title"],c["severity"],c["page"],c["device"],c["expected"],c["actual"],"\n".join(c["steps"]),c["recommendation"],c["verification"]] for c in data["test_cases"]]
    if any(p.get("viewports") for p in data["pages"]):
        tables["Viewports"]=[["Page","Profile","Size","Status","Usable width","Document width","Overflow px","Failed images","Note"]]+[[p["url"],v["profile"],f'{v["width"]} × {v["height"]}',v["status"],(v.get("layout") or {}).get("viewport_width"),(v.get("layout") or {}).get("document_width"),(v.get("layout") or {}).get("overflow_px"),(v.get("layout") or {}).get("broken_image_count"),v["note"]] for p in data["pages"] for v in p.get("viewports",[])]
    if data.get("regression"):
        tables["Regression"]=[["ID","Status","Severity","Finding","Page","Viewport"]]+[[r["id"],r["status"],r["severity"],r["title"],r["page"],r["device"]] for r in data["regression"]["items"]]
    analysis=display_summary(data)
    if analysis.get("suggestions"):
        tables["Verification advice"]=[["Severity","Check","Count","Verification action","Source"]]+[[r.get("severity","—"),r["check"],r.get("count"),r["verification"],r.get("source","AI")] for r in analysis["suggestions"]]
    return tables

def export_report(data,fmt):
    tables=rows(data)
    analysis=display_summary(data)
    if fmt=="xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        wb=Workbook(); wb.remove(wb.active)
        summary=wb.create_sheet("Summary")
        for row in [["WebAudit Lab V"+data.get("version","3.1"),data["url"]],["Pages",len(data["pages"])],["Findings",len(data["findings"])],["Links checked",len(data["links"])],["Scope","Read-only, heuristics; not a security/accessibility certification"],["Analysis",analysis.get("mode","")],["Status",analysis.get("status","")],["Model",analysis.get("model","")],["AI request time (s)",analysis.get("elapsed_seconds")],["Recommendations",analysis.get("overview",analysis.get("text",""))],["Analysis note",analysis.get("note","")]]:
            summary.append(row)
        if data.get("regression"):
            summary.append(["Baseline",data["regression"].get("baseline_at") or "First saved scan"])
            summary.append(["Regression qualification",data["regression"]["note"]])
        for name,table in tables.items():
            sheet=wb.create_sheet(name)
            for row in table: sheet.append([v[:32000] if isinstance(v,str) else v for v in row])
        for sheet in wb:
            sheet.freeze_panes="A2"
            if sheet!=summary: sheet.auto_filter.ref=sheet.dimensions
            for cell in sheet[1]:
                cell.fill=PatternFill("solid",fgColor="17354A");cell.font=Font(color="FFFFFF",bold=True)
            for row in sheet:
                for cell in row:
                    if isinstance(cell.value,str): cell.data_type="s"
                    cell.alignment=Alignment(vertical="top",wrap_text=True)
            for i in range(1,sheet.max_column+1):
                sheet.column_dimensions[get_column_letter(i)].width=50 if i==1 or i==sheet.max_column else 25
        if "Verification advice" in wb.sheetnames:
            advice=wb["Verification advice"]
            for col,width in {"A":14,"B":38,"C":12,"D":85,"E":14}.items(): advice.column_dimensions[col].width=width
            for idx,row in enumerate(advice.iter_rows(min_row=2),2):
                import math
                advice.row_dimensions[idx].height=max(32,min(160,16*(math.ceil(len(str(row[3].value or ""))/78)+1)))
        summary.column_dimensions["B"].width=85
        for idx,row in enumerate(summary.iter_rows(min_row=2),2):
            import math
            value=str(row[1].value or "")
            summary.row_dimensions[idx].height=max(18,min(400,16*(sum(max(1,math.ceil(len(line)/80)) for line in value.splitlines())+1)))
        stream=io.BytesIO();wb.save(stream);return stream.getvalue(),"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","xlsx"
    if fmt=="html":
        e=lambda s:html.escape(str(s if s is not None else "—"))
        parts=['<!doctype html><html lang="en"><meta charset="utf-8"><title>WebAudit report</title><style>body{font:15px system-ui;margin:32px auto;max-width:1200px;padding:0 20px;color:#172a39}table{border-collapse:collapse;width:100%;table-layout:fixed}td,th{border:1px solid #cbd5df;padding:8px;text-align:left;overflow-wrap:anywhere;vertical-align:top}th{background:#e3eef2}h1{color:#087c72}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>WebAudit Lab — V'+e(data.get('version','3.1'))+' report</h1><p>'+e(data["url"])+'</p><p>Read-only, heuristic audit. Manual verification required.</p>']
        if data.get("regression"):
            parts.append("<p>Baseline: "+e(data["regression"].get("baseline_at") or "First saved scan")+". "+e(data["regression"]["note"])+"</p>")
        parts.append("<h2>Analysis summary</h2><p>"+e(analysis.get("mode",""))+"</p>")
        if analysis.get("model"): parts.append("<p>Model: "+e(analysis["model"])+"</p>")
        if analysis.get("elapsed_seconds") is not None: parts.append("<p>AI request time: "+e(analysis["elapsed_seconds"])+" s</p>")
        if analysis.get("status"): parts.append("<p>Status: "+e(analysis["status"])+"</p>")
        parts.append("<pre>"+e(analysis.get("overview",analysis.get("text","")))+"</pre><p>"+e(analysis.get("note",""))+"</p>")
        for name,table in tables.items():
            parts.append("<h2>"+name+"</h2><table>")
            for i,row in enumerate(table):
                tag="th" if i==0 else "td";parts.append("<tr>"+"".join(f"<{tag}>{e(v)}</{tag}>" for v in row)+"</tr>")
            parts.append("</table>")
        parts.append("</html>")
        return "".join(parts).encode(),"text/html; charset=utf-8","html"
    if fmt=="pdf":
        from pdf_report import render_pdf
        return render_pdf(data),"application/pdf","pdf"
    raise ValueError("Unsupported export format.")
