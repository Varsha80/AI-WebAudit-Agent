"""Bounded viewport probes. Layout checks are heuristic, never pixel-perfect assertions."""
PROFILES = {"Desktop": (1280, 800), "Tablet": (768, 1024), "Mobile": (390, 844)}
MAX_SCREENSHOT_BYTES = 160_000

LAYOUT_SCRIPT = """() => {
  const root=document.documentElement, body=document.body;
  const vw=root.clientWidth, width=Math.max(root.scrollWidth, body?.scrollWidth||0);
  const overflow=Math.max(0,width-vw);
  const label=e=>[e.tagName.toLowerCase(),e.id?'#'+e.id.slice(0,80):'',...Array.from(e.classList||[]).slice(0,2).map(x=>'.'+x.slice(0,50))].join('');
  const candidates=[];
  if(overflow>2){
    for(const e of document.querySelectorAll('body *')){
      const b=e.getBoundingClientRect(), s=getComputedStyle(e);
      if(b.width>0 && b.height>0 && s.visibility!=='hidden' && s.display!=='none' && b.right>vw+2){
        candidates.push({element:label(e),right:Math.round(b.right),width:Math.round(b.width)});
        if(candidates.length>=8)break;
      }
    }
  }
  const broken=Array.from(document.images).filter(e=>e.complete && e.naturalWidth===0 && (e.currentSrc||e.getAttribute('src')) && e.getBoundingClientRect().width>0);
  return {viewport_width:vw,document_width:width,overflow_px:overflow,overflow_elements:candidates,
    broken_image_count:broken.length,broken_images:broken.slice(0,8).map(e=>({element:label(e),source:(e.currentSrc||e.getAttribute('src')||'').slice(0,180)}))};
}"""

def result(profile, timing=None, screenshot=None, note=""):
    width,height = PROFILES[profile]
    timing=timing or {}
    layout=timing.get("layout")
    return {"profile":profile,"width":width,"height":height,"status":"Checked" if layout is not None else "Not checked",
            "layout":layout,"screenshot":screenshot,"note":note,
            "performance":{k:v for k,v in timing.items() if k!="layout"}}

def findings(page, view):
    from recommendations import remediation
    if view["status"]!="Checked": return []
    layout=view["layout"]; profile=view["profile"]; output=[]
    def add(title,detail,evidence):
        output.append({"severity":"Medium","title":title,"detail":detail,"page":page,"device":profile,
                       "evidence":evidence,"recommendation":remediation(title)})
    if layout["overflow_px"]>2:
        add("Horizontal layout overflow",f"{profile}: document exceeds the usable viewport by {layout['overflow_px']} px. Review layout; intentional overflow is possible.",
            [{"viewport_width":layout["viewport_width"],"document_width":layout["document_width"],"overflow_px":layout["overflow_px"]}]+layout["overflow_elements"])
    if layout["broken_image_count"]:
        add("Rendered images failed to load",f"{profile}: {layout['broken_image_count']} visible image(s) completed without intrinsic width. Verify load restrictions and image URLs.",
            layout["broken_images"])
    return output
