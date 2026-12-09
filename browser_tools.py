"""Experimental controls for trusted synthetic fixtures only."""
import secrets

class BrowserTools:
    def __init__(self,page):
        self.page=page
        self.refs={}
    async def observe(self):
        self.refs={}
        result=[]
        # Explicit fixture opt-in prevents arbitrary buttons or submission.
        for el in await self.page.locator('[data-qp-safe="true"]:visible').element_handles():
            if len(result)>=40:
                break
            meta=await el.evaluate("""e=>({tag:e.tagName.toLowerCase(),type:e.type||'',label:(e.getAttribute('aria-label')||e.innerText||e.placeholder||'').slice(0,120),options:e.tagName==='SELECT'?Array.from(e.options).slice(0,30).map(o=>({value:o.value.slice(0,120),label:o.text.slice(0,120)})):[]})""")
            op=operation(meta)
            if not op:
                continue
            ref=secrets.token_hex(8)
            self.refs[ref]=(el,op)
            result.append(dict(meta,ref=ref,operation=op))
        return result
    async def act(self,d):
        entry=self.refs.get(d.get("ref"))
        self.refs={}
        if not entry or entry[1]!=d.get("operation"):
            return {"error":"invalid or stale control reference"}
        el,op=entry
        try:
            if not await el.evaluate("(e)=>e.isConnected && e.dataset.qpSafe==='true' && !e.disabled"):
                return {"error":"control changed"}
            value=d.get("value","")
            if len(value)>120:
                return {"error":"value too long"}
            if op=="fill":
                await el.fill(value,timeout=3000)
            elif op=="select":
                await el.select_option(value=value,timeout=3000)
            else:
                await el.click(timeout=3000)
            return {"operation":op,"url":self.page.url}
        except Exception as exc:
            return {"error":type(exc).__name__}

def operation(meta):
    tag,t=meta["tag"],meta["type"]
    if tag=="input" and t in {"text","search","number"}:
        return "fill"
    if tag=="select":
        return "select"
    if tag=="button" and t=="button":
        return "click"
    return None
