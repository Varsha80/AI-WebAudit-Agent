"""Bounded read-only website QA. All results are observations, not certifications."""
import os, time, json, base64, re
from collections import Counter, deque
from urllib.parse import urljoin, urlsplit, urldefrag, quote, parse_qsl, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler, urlopen
from recommendations import remediation, local_summary
from ai_review import model_advice, request_spec, successful_result, rules_result, MAX_OUTPUT_TOKENS, AI_TIMEOUT
from responsive import PROFILES, LAYOUT_SCRIPT, MAX_SCREENSHOT_BYTES, result as view_result, findings as view_findings
from urllib.error import HTTPError, URLError
from html.parser import HTMLParser

MAX_LINKS = 100
MAX_PAGES = 10
MAX_HTML = 2_000_000

def validate_url(url):
    if not isinstance(url,str): raise ValueError("Enter a URL.")
    p=urlsplit(url.strip())
    if p.scheme not in ("http","https") or not p.hostname or p.username or p.password:
        raise ValueError("Enter a valid http:// or https:// URL without credentials.")
    _=p.port
    return urldefrag(url.strip()).url

def origin(url):
    p=urlsplit(url)
    return p.scheme,p.hostname,p.port or (443 if p.scheme=="https" else 80)

def safe_link(url):
    p=urlsplit(url)
    # Avoid common state-changing and administrative GET routes.
    bad=r"(?:^|[/_-])(logout|log-out|signout|sign-out|delete|remove|unsubscribe|cart|checkout|wp-admin|wp-login|xmlrpc)(?:[./_-]|$)"
    if re.search(bad,unquote(p.path),re.I): return False
    return not any(k.lower() in {"action","add-to-cart","remove_item","_wpnonce","nonce","token","password","key"} for k,v in parse_qsl(p.query))

class ScopedRedirect(HTTPRedirectHandler):
    def __init__(self, scope): self.scope=scope
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            newurl=validate_url(newurl)
            if origin(newurl)!=self.scope or not safe_link(newurl):
                raise ValueError("out of audit scope")
        except ValueError:
            raise HTTPError(req.full_url, code, "Redirect not followed: outside the authorized origin or excluded route", headers, fp)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url, method="GET", scope=None):
    start=time.perf_counter()
    req=Request(url,method=method,headers={"User-Agent":"WebAuditLab/2.0","Accept":"text/html,application/xhtml+xml,*/*;q=0.5"})
    try:
        with build_opener(ScopedRedirect(scope or origin(url))).open(req,timeout=8) as res:
            raw=res.read(MAX_HTML+1) if method=="GET" else b""
            return {"status":res.status,"url":res.geturl(),"raw":raw,"ms":round((time.perf_counter()-start)*1000),"type":res.headers.get_content_type(),"note":""}
    except HTTPError as e:
        note=str(e.reason)
        return {"status":e.code,"url":e.geturl(),"raw":b"","ms":round((time.perf_counter()-start)*1000),"type":"","note":note}
    except (URLError, TimeoutError, OSError, ValueError) as e:
        return {"status":0,"url":url,"raw":b"","ms":round((time.perf_counter()-start)*1000),"type":"","note":str(e)[:240]}

def element(tag, attrs):
    keys=("id","name","type","class","src","alt","placeholder","aria-label","aria-labelledby","for")
    return "<"+tag+"".join(f' {k}={json.dumps(str(attrs[k])[:180],ensure_ascii=False)}' for k in keys if k in attrs)+">"

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]; self.images=[]; self.inputs=[]; self.labels=set(); self.ids={}
        self.title=""; self.in_title=False; self.lang=""; self.h1=[]; self.current_h1=None
        self.forms=0; self.buttons=0; self.description=False; self.viewport=False; self.base=None
        self.anchor=None; self.label_depth=0
    def handle_starttag(self,tag,attrs):
        a={k:v or "" for k,v in attrs}; line=self.getpos()[0]
        if a.get("id"): self.ids.setdefault(a["id"],[]).append({"element":element(tag,a),"line":line})
        if tag=="html": self.lang=a.get("lang","")
        if tag=="title": self.in_title=True
        if tag=="base" and a.get("href") and self.base is None: self.base=a["href"]
        if tag=="a" and a.get("href"):
            self.anchor={"href":a["href"],"text":a.get("aria-label",""),"line":line}; self.links.append(self.anchor)
        if tag=="img":
            self.images.append({"attrs":a,"element":element(tag,a),"line":line})
            if self.anchor and a.get("alt"): self.anchor["text"]+=" "+a["alt"]
        if tag=="h1":
            self.current_h1={"text":"","line":line}; self.h1.append(self.current_h1)
        if tag=="meta":
            if a.get("name","").lower()=="description" and a.get("content"): self.description=True
            if a.get("name","").lower()=="viewport": self.viewport=True
        if tag=="label":
            self.label_depth+=1
            if a.get("for"): self.labels.add(a["for"])
        if tag=="form": self.forms+=1
        if tag=="button": self.buttons+=1
        if tag in ("input","textarea","select") and a.get("type","").lower() not in ("hidden","submit","button","reset","image"):
            self.inputs.append({"attrs":a,"element":element(tag,a),"line":line,"wrapped":self.label_depth>0})
    def handle_endtag(self,tag):
        if tag=="title": self.in_title=False
        if tag=="a": self.anchor=None
        if tag=="h1": self.current_h1=None
        if tag=="label": self.label_depth=max(0,self.label_depth-1)
    def handle_data(self,data):
        if self.in_title: self.title+=data
        if self.anchor: self.anchor["text"]+=data
        if self.current_h1 is not None: self.current_h1["text"]+=data

def compact(s): return " ".join(str(s).split())[:300]

def render_page(browser,url,scope,capture,viewport=(1280,800)):
    ctx=browser.new_context(viewport={"width":viewport[0],"height":viewport[1]},accept_downloads=False,service_workers="block")
    errors=[]; blocked=Counter(); tab=ctx.new_page(); note=""
    def route_handler(route):
        r=route.request
        try:
            # Restrict document navigation to authorized origin; passive CDN assets can load.
            allowed=r.method in ("GET","HEAD") and safe_link(r.url)
            if r.is_navigation_request() and origin(r.url)!=scope: allowed=False
            if r.resource_type in ("xhr","fetch","eventsource","websocket") and origin(r.url)!=scope: allowed=False
        except Exception: allowed=False
        if allowed: route.continue_()
        else:
            blocked[r.resource_type]+=1
            route.abort()
    def on_error(e):
        if len(errors)<10:
            errors.append({"message":str(e)[:500],"stack":str(getattr(e,"stack","") or "")[:1500]})
    tab.on("pageerror",on_error)
    ctx.route("**/*",route_handler)
    if hasattr(ctx,"route_web_socket"): ctx.route_web_socket("**/*",lambda ws: ws.close())
    try:
        response=tab.goto(url,wait_until="domcontentloaded",timeout=15000)
        try: tab.wait_for_load_state("load",timeout=5000)
        except Exception: note="Browser load event not reached within 5 seconds after DOM ready."
        if origin(tab.url)!=scope: raise ValueError("Browser navigated outside the authorized origin.")
        if response and response.status>=400: raise ValueError(f"Browser received HTTP {response.status}.")
        timing=tab.evaluate("""() => {const n=performance.getEntriesByType('navigation')[0]; if(!n)return {}; const round=x=>Math.round(x);return {ttfb_ms:round(n.responseStart-n.startTime),dom_content_loaded_ms:n.domContentLoadedEventEnd?round(n.domContentLoadedEventEnd):null,load_ms:n.loadEventEnd?round(n.loadEventEnd):null,transfer_bytes:n.transferSize,resource_count:performance.getEntriesByType('resource').length};}""")
        try: timing["layout"]=tab.evaluate(LAYOUT_SCRIPT)
        except Exception: note+=" Layout measurement unavailable."
        html=tab.content()
        if len(html)>MAX_HTML: raise ValueError("Rendered HTML exceeded audit size limit.")
        shot=None
        if capture:
            try:
                for quality in (65,40,20):
                    raw=tab.screenshot(type="jpeg",quality=quality,timeout=5000)
                    if len(raw)<=MAX_SCREENSHOT_BYTES:
                        shot=base64.b64encode(raw).decode(); break
                if shot is None: note+=" Screenshot exceeded storage limit."
            except Exception: note+=" Screenshot failed."
        return html,tab.url,shot,errors,timing,note,response.status if response else None,dict(blocked)
    finally: ctx.close()

def inspect_page(url, fetched, browser=None, capture=False):
    html=fetched["raw"].decode("utf-8",errors="replace"); final=fetched["url"]
    render="HTML only"; screenshot=None; errors=[]; timing={}; note=""; browser_status=None; blocked={}
    if browser is not None:
        try:
            html,final,screenshot,errors,timing,note,browser_status,blocked=render_page(browser,url,origin(url),capture)
            render="Chromium"
        except Exception as e: note="Browser pass failed; using downloaded HTML: "+str(e)[:250]
    page=Page(); page.feed(html)
    findings=[]
    def check(cond,severity,title,detail,evidence=None):
        if cond: findings.append({"severity":severity,"title":title,"detail":detail,"page":final,"evidence":evidence or [],"recommendation":remediation(title)})
    check(not page.title.strip(),"Medium","Missing page title","Add a descriptive title element.")
    check(not page.lang,"Medium","Missing document language","Set the html lang attribute.")
    check(not page.h1,"Medium","Missing H1","Add a clear primary heading.")
    check(len(page.h1)>1,"Low","Multiple H1 headings",f"Found {len(page.h1)}; review the heading structure (not inherently invalid).",[{"heading":compact(x["text"]),"line":x["line"]} for x in page.h1[:20]])
    check(not page.description,"Low","Missing meta description","Add a concise meta description.")
    check(not page.viewport,"Medium","Missing responsive viewport","Add a viewport meta tag.")
    missing=[{"element":x["element"],"line":x["line"]} for x in page.images if "alt" not in x["attrs"]]
    check(missing,"Medium","Images without alt attributes",f"{len(missing)} image(s). Decorative images may use empty alt text.",missing[:20])
    unlabeled=[]
    for x in page.inputs:
        a=x["attrs"]
        if not (a.get("aria-label") or any(i in page.ids for i in a.get("aria-labelledby","").split()) or a.get("id") in page.labels or x["wrapped"]):
            unlabeled.append({"element":x["element"],"line":x["line"],"name":a.get("name") or a.get("id") or "(unnamed)"})
    check(unlabeled,"Medium","Potential unlabeled form controls",f"{len(unlabeled)} control(s) lack a recognized label; verify accessible names manually.",unlabeled[:20])
    duplicates=[{"id":k,"occurrences":v[:10]} for k,v in page.ids.items() if len(v)>1]
    check(duplicates,"Medium","Duplicate HTML IDs",f"{len(duplicates)} duplicated identifier(s).",duplicates[:20])
    check(urlsplit(final).scheme!="https","Low","HTTP connection","Use HTTPS for production sites; localhost demos are exempt.")
    for error in errors:
        network_like=bool(re.search(r"failed to fetch|networkerror|network request failed|load failed",error["message"],re.I))
        if network_like and blocked:
            check(True,"Medium","Browser network error (review)","A fetch/network error occurred while audit request restrictions were active. Reproduce outside the audit before treating it as a site defect.",[error,{"blocked_request_types":blocked}])
        else:
            check(True,"High","Browser JavaScript errors","Uncaught page error observed; impact and cause require manual verification.",[error])
    base=urljoin(final,page.base or "")
    candidates=[]
    for l in page.links:
        try:
            target=validate_url(urljoin(base,l["href"]))
            if target!=final: candidates.append({"url":target,"source":final,"anchor":compact(l["text"]) or "(no text)","line":l["line"]})
        except ValueError: continue
    return {"url":final,"title":page.title.strip() or "Untitled","status":fetched["status"],"latency":fetched["ms"],"render":render,"browser_note":note,"findings":findings,"forms":page.forms,"buttons":page.buttons,"images":len(page.images),"errors":errors,"screenshot":screenshot,"screenshot_mime":"image/jpeg","performance":timing,"browser_status":browser_status,"blocked_requests":blocked,"candidates":candidates}

def audit(url,browser=True,max_links=15,max_pages=1,responsive=False):
    if type(browser)!=bool or type(responsive)!=bool: raise ValueError("Browser and responsive options must be boolean.")
    if responsive and not browser: raise ValueError("Responsive viewport testing requires Chromium.")
    url=validate_url(url); scope=origin(url)
    if not safe_link(url): raise ValueError("Excluded potentially state-changing or administrative route.")
    if type(max_links)!=int or not 1<=max_links<=MAX_LINKS: raise ValueError("Link limit must be 1–100.")
    if type(max_pages)!=int or not 1<=max_pages<=MAX_PAGES: raise ValueError("Page limit must be 1–10.")
    pages=[]; links={}; queue=deque([url]); scheduled={url}; visited=set(); skipped=set(); crawl_notes=[]; browser_note=""
    manager=None; chromium=None
    if browser:
        try:
            from playwright.sync_api import sync_playwright
            manager=sync_playwright().start()
            options={"headless":True}
            if os.getenv("CHROMIUM_PATH"): options["executable_path"]=os.environ["CHROMIUM_PATH"]
            chromium=manager.chromium.launch(**options)
        except Exception as e: browser_note="Chromium unavailable; static HTML fallback. "+str(e)[:200]
    try:
        while queue and len(pages)<max_pages:
            current=queue.popleft()
            if current in visited: continue
            visited.add(current)
            fetched=fetch(current,scope=scope)
            if not 200<=fetched["status"]<300 or fetched["type"] not in ("text/html","application/xhtml+xml") or len(fetched["raw"])>MAX_HTML:
                if not pages: raise RuntimeError(f"Target did not return a usable HTML page (HTTP {fetched['status'] or 'network error'}). {fetched['note']}")
                crawl_notes.append({"url":current,"status":fetched["status"],"reason":fetched["note"] or "Not usable HTML or size limit exceeded."})
                continue
            final=fetched["url"]
            if any(p["url"]==final for p in pages): continue
            visited.add(final)
            p=inspect_page(current,fetched,chromium,capture=responsive or not pages)
            if responsive:
                views=[]
                for profile, viewport in PROFILES.items():
                    if not chromium or p["render"]!="Chromium":
                        view=view_result(profile,note=p["browser_note"] or browser_note or "Chromium unavailable.")
                    elif profile=="Desktop":
                        view=view_result(profile,p["performance"],p["screenshot"],p["browser_note"])
                    else:
                        try:
                            _, actual, shot, _, timing, note, _, blocked=render_page(chromium,current,scope,True,viewport)
                            if actual!=p["url"]: raise ValueError("Viewport redirected to a different page.")
                            view=view_result(profile,timing,shot,note)
                            if blocked: view["note"]+=" Restricted requests: "+str(blocked)
                        except Exception as exc: view=view_result(profile,note=str(exc)[:240])
                    views.append(view)
                    p["findings"].extend(view_findings(p["url"],view))
                p["viewports"]=views
            if browser_note: p["browser_note"]=browser_note
            pages.append(p)
            for source in p.pop("candidates"):
                target=source["url"]
                if origin(target)!=scope or not safe_link(target):
                    skipped.add(target); continue
                if target not in links:
                    if len(links)>=max_links: skipped.add(target); continue
                    result=fetch(target,"HEAD",scope)
                    # Confirm apparent broken links via GET; some sites reject HEAD.
                    method="HEAD"
                    if result["status"] in (404,410,403,405,501,0):
                        result=fetch(target,"GET",scope); method="GET"
                    code=result["status"]
                    state="OK" if 200<=code<300 else "Broken" if code in (404,410) else "Review"
                    links[target]={"url":target,"status":code,"state":state,"ms":result["ms"],"method":method,"final_url":result["url"],"note":result["note"],"content_type":result["type"],"sources":[]}
                l=links[target]
                if source not in l["sources"] and len(l["sources"])<30: l["sources"].append(source)
                if l["state"]=="OK" and l["content_type"] in ("text/html","application/xhtml+xml") and target not in scheduled and target not in visited and len(pages)+len(queue)<max_pages:
                    scheduled.add(target); queue.append(target)
        findings=[f for p in pages for f in p["findings"]]
        for l in links.values():
            if l["state"]!="OK":
                findings.append({"severity":"High" if l["state"]=="Broken" else "Medium","title":"Broken link" if l["state"]=="Broken" else "Link requires review","detail":f"HTTP {l['status'] or 'network error'}: {l['url']}","page":l["sources"][0]["source"],"destination":l["url"],"evidence":l["sources"],"recommendation":remediation("Broken link" if l["state"]=="Broken" else "Link requires review")})
        first=pages[0]
        return {**first,"version":"3.1","pages":pages,"findings":findings,"links":list(links.values()),"skipped":len(skipped),"scope":{"target":url,"browser":browser,"responsive":responsive,"max_links":max_links,"max_pages":max_pages,"pages_audited":len(pages),"origin":url,"crawl_attempted":len(visited),"crawl_notes":crawl_notes}}
    finally:
        if chromium: chromium.close()
        if manager: manager.stop()

def report(audit_result,provider="gemini"):
    if provider=="rules": return rules_result(audit_result)
    if provider not in ("ollama","gemini"): raise ValueError("Unknown analysis provider.")
    if not audit_result["findings"]:
        return rules_result(audit_result,mode="Local summary (AI not needed)",note="No findings to send to AI.",status="skipped")
    prompt,schema,allowed=request_spec(audit_result)
    if provider=="ollama":
        model=os.getenv("OLLAMA_MODEL","qwen2.5:1.5b").strip()
        if not model or "cloud" in model.lower():
            return rules_result(audit_result,mode="Local summary (Ollama unavailable)",note="Choose a downloaded local model, not a cloud model.",status="fallback")
        start=time.perf_counter()
        try:
            payload=json.dumps({"model":model,"prompt":prompt,"stream":False,"format":schema,
                                "options":{"temperature":0.0,"num_predict":MAX_OUTPUT_TOKENS,"num_ctx":4096}}).encode()
            req=Request("http://127.0.0.1:11434/api/generate",data=payload,headers={"Content-Type":"application/json"})
            with build_opener(ProxyHandler({}),ScopedRedirect(origin(req.full_url))).open(req,timeout=AI_TIMEOUT) as res: result=json.load(res)
        except Exception:
            return rules_result(audit_result,mode="Local summary (Ollama unavailable)",model=model,elapsed=time.perf_counter()-start,
                note="Ollama request failed or timed out. Check the local service and downloaded model. No paid API was called.",status="fallback")
        try:
            if not isinstance(result,dict) or result.get("done") is not True or result.get("done_reason")=="length": raise ValueError("Generation incomplete.")
            return successful_result(audit_result,"Ollama local AI",model,result.get("response"),allowed,time.perf_counter()-start)
        except (ValueError,TypeError):
            return rules_result(audit_result,mode="Local summary (AI response incomplete or invalid)",model=model,elapsed=time.perf_counter()-start,
                note="The local model did not return complete valid advice. Raw model output was discarded and measured findings were retained.",status="fallback")
    key=os.getenv("GEMINI_API_KEY"); model=os.getenv("GEMINI_MODEL")
    if not key or not model: return rules_result(audit_result,mode="Local summary",note="Gemini not configured.",status="fallback")
    start=time.perf_counter()
    try:
        req=Request("https://generativelanguage.googleapis.com/v1beta/models/"+quote(model,safe="")+":generateContent",data=json.dumps({"contents":[{"parts":[{"text":prompt}]}]}).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
        with urlopen(req,timeout=25) as res: result=json.load(res)
        candidate=result["candidates"][0]
        output="\n".join(p["text"] for p in candidate["content"]["parts"] if "text" in p and not p.get("thought"))
    except Exception:
        return rules_result(audit_result,mode="Local summary (AI unavailable)",model=model,elapsed=time.perf_counter()-start,status="fallback")
    try:
        if candidate.get("finishReason") not in (None,"STOP"): raise ValueError("Generation incomplete.")
        return successful_result(audit_result,"Gemini AI",model,output,allowed,time.perf_counter()-start)
    except (ValueError,TypeError):
        return rules_result(audit_result,mode="Local summary (AI response incomplete or invalid)",model=model,elapsed=time.perf_counter()-start,
            note="Model output was discarded; rule-based advice is shown.",status="fallback")
