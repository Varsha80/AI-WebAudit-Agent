"""Offline report generation; untrusted website evidence is rendered as text."""
import io, json, html
from recommendations import remediation

def rows(data):
    findings=[["Severity","Finding","Page","Detail","Evidence","Recommended action"]]+[[f["severity"],f["title"],f["page"],f["detail"],json.dumps(f.get("evidence",[]),ensure_ascii=False),f.get("recommendation") or remediation(f["title"])] for f in data["findings"]]
    links=[["URL","HTTP","Result","Time (ms)","Method","Sources"]]+[[l["url"],l["status"],l["state"],l["ms"],l["method"],json.dumps(l["sources"],ensure_ascii=False)] for l in data["links"]]
    pages=[["Page","Title","HTTP","HTTP response (ms)","TTFB (ms)","DOM ready (ms)","Load (ms)","Render"]]+[[p["url"],p["title"],p["status"],p["latency"],p["performance"].get("ttfb_ms"),p["performance"].get("dom_content_loaded_ms"),p["performance"].get("load_ms"),p["render"]] for p in data["pages"]]
    return {"Pages":pages,"Findings":findings,"Links":links}

def export_report(data,fmt):
    tables=rows(data)
    if fmt=="xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        wb=Workbook(); wb.remove(wb.active)
        summary=wb.create_sheet("Summary")
        for row in [["WebAudit Lab V2.1",data["url"]],["Pages",len(data["pages"])],["Findings",len(data["findings"])],["Links checked",len(data["links"])],["Scope","Read-only, heuristics; not a security/accessibility certification"],["AI",data.get("summary",{}).get("mode","")],["Recommendations",data.get("summary",{}).get("text","")]]:
            summary.append(row)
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
        stream=io.BytesIO();wb.save(stream);return stream.getvalue(),"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","xlsx"
    if fmt=="html":
        e=lambda s:html.escape(str(s if s is not None else "—"))
        parts=['<!doctype html><html lang="en"><meta charset="utf-8"><title>WebAudit report</title><style>body{font:15px system-ui;margin:32px auto;max-width:1200px;padding:0 20px;color:#172a39}table{border-collapse:collapse;width:100%;table-layout:fixed}td,th{border:1px solid #cbd5df;padding:8px;text-align:left;overflow-wrap:anywhere;vertical-align:top}th{background:#e3eef2}h1{color:#087c72}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>WebAudit Lab — V2.1 report</h1><p>'+e(data["url"])+'</p><p>Read-only, heuristic audit. Manual verification required.</p>']
        for name,table in tables.items():
            parts.append("<h2>"+name+"</h2><table>")
            for i,row in enumerate(table):
                tag="th" if i==0 else "td";parts.append("<tr>"+"".join(f"<{tag}>{e(v)}</{tag}>" for v in row)+"</tr>")
            parts.append("</table>")
        parts.append("<h2>Recommendations</h2><pre>"+e(data.get("summary",{}).get("text",""))+"</pre></html>")
        return "".join(parts).encode(),"text/html; charset=utf-8","html"
    if fmt=="pdf":
        from pdf_report import render_pdf
        return render_pdf(data),"application/pdf","pdf"
    raise ValueError("Unsupported export format.")
