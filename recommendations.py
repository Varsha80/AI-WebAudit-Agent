"""Deterministic recommendations; no model or network calls needed."""
from collections import Counter
ACTIONS={
"Horizontal layout overflow":"Reproduce at the indicated viewport width; inspect wide elements and fixed widths, constrain content to its container, and retest at that width.",
"Rendered images failed to load":"Check the image response and URL in a normal browser; confirm the image is available and renders without audit restrictions.",
"Broken link":"Verify the destination in a normal browser; correct the source link or restore/redirect the missing page, then retest.",
"Link requires review":"Open the destination manually and check redirects, authorization, and network conditions before classifying it as broken.",
"Browser JavaScript errors":"Reproduce in a normal browser with DevTools Console and Network open; locate the stack and fix the underlying script or request.",
"Browser network error (review)":"Reproduce in a normal browser. Audit restrictions may have blocked the request; do not treat this as a confirmed site defect without verification.",
"Duplicate HTML IDs":"Give repeated elements unique IDs, update any dependent CSS or JavaScript selectors, and check interactive behavior.",
"Potential unlabeled form controls":"Check the accessible name; add an associated label or suitable aria-label where missing, then test with assistive technology.",
"Images without alt attributes":"Provide meaningful alternative text for informative images and empty alt attributes for purely decorative images.",
"Multiple H1 headings":"Review the document outline and use suitable heading levels; multiple H1 elements are not inherently invalid.",
"Missing H1":"Add a meaningful primary heading and verify the heading hierarchy.",
"Missing page title":"Add a concise and descriptive HTML title for the page.",
"Missing document language":"Set the html lang attribute to the page's primary language.",
"Missing meta description":"Add a concise, unique description of the page content.",
"Missing responsive viewport":"Add a responsive viewport meta tag and check the layout at mobile sizes.",
"HTTP connection":"For production, serve pages over HTTPS and redirect HTTP; local demo URLs are exempt.",
}
def remediation(title): return ACTIONS.get(title,"Review the evidence manually and retest after making the appropriate correction.")
def local_summary(data):
    findings=data["findings"]; counts=Counter(f["severity"] for f in findings)
    broken=sum(l["state"]=="Broken" for l in data.get("links",[]))
    text=f"Audited {len(data.get('pages',[])) or 1} page(s); {len(findings)} findings ({counts['High']} high, {counts['Medium']} medium, {counts['Low']} low). {broken} unique link(s) returned a confirmed 404/410 during the audit. "
    if findings:
        ordered=sorted(findings,key=lambda f: {"High":0,"Medium":1,"Low":2}.get(f["severity"],3))
        seen=set(); steps=[]
        for f in ordered:
            if f["title"] not in seen:
                seen.add(f["title"]);steps.append(f"- {f['title']}: {remediation(f['title'])}")
        text+="Prioritized review:\n"+"\n".join(steps)
    else: text+="No findings observed by the checks performed; this is not proof the site is defect-free."
    text+="\nRe-test after fixes; single-run performance timings and heuristic findings require manual verification."
    return text
