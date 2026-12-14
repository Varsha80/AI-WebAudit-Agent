"""Structured AI advice. Only observed check names and counts go to providers."""
import json
from collections import Counter
from recommendations import local_summary, remediation

RANK={"High":0,"Medium":1,"Low":2}
MAX_AI_CHECKS=6
MAX_OUTPUT_TOKENS=960
AI_TIMEOUT=240

def check_rows(data):
    counts=Counter(f["title"] for f in data["findings"])
    severity={}
    for f in data["findings"]:
        title,sev=f["title"],f["severity"]
        if title not in severity or RANK.get(sev,3)<RANK.get(severity[title],3):
            severity[title]=sev
    return sorted([{"check":title,"severity":severity[title],"count":count} for title,count in counts.items()],
                  key=lambda x:(RANK.get(x["severity"],3),-x["count"],x["check"]))

def request_spec(data):
    checks=check_rows(data)[:MAX_AI_CHECKS]
    names=[item["check"] for item in checks]
    schema={"type":"object","properties":{
        "summary":{"type":"string"},
        "suggestions":{"type":"array","maxItems":len(names),"items":{"type":"object","properties":{
            "check":{"type":"string","enum":names},"verification":{"type":"string"}},
            "required":["check","verification"],"additionalProperties":False}}},
        "required":["summary","suggestions"],"additionalProperties":False}
    facts={"counts":dict(Counter(f["severity"] for f in data["findings"])),"checks":checks}
    prompt=("You are a QA analyst. Return a complete JSON object and nothing else. "
            "Use only these observed check names, severities and counts. "
            "Write a short summary (at most 45 words), then exactly one brief, practical manual verification suggestion (at most 22 words) for each listed check in order. "
            "Do not invent site details, assign priorities or claim an issue is fixed or confirmed. "
            "A browser network error (review) may be due to restricted requests. "
            "Multiple H1 headings are not inherently invalid. "
            "Schema: "+json.dumps(schema,separators=(",",":"))+"\nFacts: "+json.dumps(facts,separators=(",",":")))
    return prompt,schema,names

def _plain(value,max_length):
    if not isinstance(value,str): return None
    value=" ".join(value.split())
    if not value or len(value)>max_length or value.startswith(("{","[","```")): return None
    return value

def model_advice(output,known):
    """Raise on invalid/incomplete JSON; drop unknown, duplicate or malformed suggestion rows."""
    if not isinstance(output,str): raise ValueError("Model returned no text.")
    value=json.loads(output)
    if not isinstance(value,dict): raise ValueError("Expected a JSON object.")
    summary=_plain(value.get("summary"),1000)
    if summary is None or not isinstance(value.get("suggestions"),list):
        raise ValueError("Missing valid summary or suggestion array.")
    allowed=set(known); seen=set(); suggestions=[]
    for item in value["suggestions"]:
        if not isinstance(item,dict): continue
        check=item.get("check")
        if not isinstance(check,str) or check not in allowed or check in seen: continue
        advice=_plain(item.get("verification"),450)
        if advice is None: continue
        seen.add(check)
        suggestions.append({"check":check,"verification":advice})
    if allowed and not suggestions: raise ValueError("No valid observed-check suggestions.")
    return summary,suggestions

def advice_rows(data, suggestions=()):
    mapping={s["check"]:s["verification"] for s in suggestions}
    return [{**c,"verification":mapping.get(c["check"],remediation(c["check"])),
             "source":"AI" if c["check"] in mapping else "Rules"} for c in check_rows(data)]

def rules_result(data,mode="Local rule-based summary (no AI)",note="",model=None,elapsed=None,status="rules"):
    text=local_summary(data)
    result={"mode":mode,"status":status,"text":text,"overview":text.split("Prioritized review:",1)[0].strip(),"suggestions":advice_rows(data)}
    if note: result["note"]=note
    if model: result["model"]=model
    if elapsed is not None: result["elapsed_seconds"]=round(elapsed,2)
    return result

def successful_result(data,mode,model,output,allowed,elapsed):
    summary,suggestions=model_advice(output,allowed)
    rows=advice_rows(data,suggestions)
    ai_count=sum(r["source"]=="AI" for r in rows)
    note="AI suggestions are advisory. Priority follows the observed audit severity, not the model."
    if ai_count<len(rows):
        note+=" Checks without validated AI advice use clearly labeled rule-based recommendations."
    return {"mode":mode,"status":"complete" if ai_count==len(rows) else "partial",
            "model":model,"elapsed_seconds":round(elapsed,2),"text":summary,
            "suggestions":rows,"note":note}

def display_summary(data):
    """Safely present V3.0 saved reports without rewriting their database records."""
    info=data.get("summary") or {}
    if not isinstance(info,dict): return rules_result(data,note="Earlier analysis was unreadable.")
    mode=info.get("mode","")
    text=info.get("text","")
    if not isinstance(text,str) or text.lstrip().startswith(("{","[","```")):
        try:
            # A complete old JSON object can be safely parsed. Truncated output cannot.
            result=successful_result(data,mode or "AI analysis",info.get("model") or "Not recorded",
                                     text,[r["check"] for r in check_rows(data)],info.get("elapsed_seconds") or 0)
            if "elapsed_seconds" not in info: result.pop("elapsed_seconds",None)
            return result
        except (ValueError,TypeError):
            return rules_result(data,mode="Local summary (earlier AI response invalid)",
                    note="Saved AI output was incomplete/unreadable. Rule-based advice is shown; retest for a new AI review.",
                    model=info.get("model"),status="fallback")
    # Normalize older suggestion rows, enriching severity/source from measured findings.
    if "status" not in info and info.get("suggestions"):
        old=[s for s in info["suggestions"] if isinstance(s,dict) and isinstance(s.get("check"),str) and _plain(s.get("verification"),450)]
        return {**info,"suggestions":advice_rows(data,old)}
    return info
