import asyncio
import json
import os
from pathlib import Path
from openai import AsyncOpenAI
from playwright.async_api import async_playwright
from policy import allowed
from harness import run_loop
from browser_tools import BrowserTools

async def patrol(origin, events):
    provider=os.getenv("QP_PROVIDER","openai")
    if provider not in {"openai","copilot"}:
        raise ValueError("Unknown provider")
    client=AsyncOpenAI(timeout=30,max_retries=0) if provider=="openai" else None
    instructions=Path("prompts/customer.md").read_text()+"\nReturn JSON with action (navigate, observe, interact, finish), goal, memory (compact rolling summary), url for navigate, report for finish. Choose only visible links or current control refs. For interact supply ref, operation (click, fill, select), and value for fill/select. Use synthetic values only. Never submit transactions. Cite observed URLs. Do not claim confirmed defects."
    async with async_playwright() as p:
        browser=await p.chromium.launch()
        try:
            context=await browser.new_context(service_workers="block",accept_downloads=False)
            async def route(r):
                if r.request.method=="GET" and allowed(r.request.url,origin):
                    await r.continue_()
                else:
                    await r.abort()
            await context.route("**/*",route)
            page=await context.new_page()
            await page.goto(origin,timeout=15000)
            links=set()
            controls=BrowserTools(page)
            async def observe():
                nonlocal links
                raw=await page.locator("a[href]:visible").evaluate_all("(els)=>els.slice(0,40).map(e=>({text:e.innerText.slice(0,120),url:e.href}))")
                raw=[x for x in raw if allowed(x["url"],origin) and len(x["url"])<=500]
                links={x["url"] for x in raw}
                return {"url":page.url,"text":(await page.locator("body").inner_text())[:4000],"links":raw,"controls":await controls.observe()}
            async def act(d):
                if d["action"]=="interact":
                    return await controls.act(d)
                if d["action"]=="observe":
                    return "Observation refreshed"
                url=d.get("url","")
                if url not in links or not allowed(url,origin):
                    return "Blocked: not an observed authorised link"
                try:
                    response=await page.goto(url,timeout=15000)
                    return {"url":page.url,"status":response.status if response else None}
                except Exception as e:
                    return {"error":type(e).__name__}
            async def decide(payload):
                response=await client.chat.completions.create(model=os.getenv("QP_MODEL","gpt-4.1-mini"),messages=[{"role":"system","content":instructions},{"role":"user","content":payload}],response_format={"type":"json_object"},max_completion_tokens=1200)
                u=response.usage
                if u is None:
                    raise RuntimeError("Missing usage")
                return json.loads(response.choices[0].message.content),(u.prompt_tokens,u.completion_tokens)
            if provider=="copilot":
                from copilot_runtime import run_copilot
                return await asyncio.wait_for(run_copilot(observe,act,events),timeout=300)
            return await asyncio.wait_for(run_loop(decide,observe,act,events),timeout=300)
        finally:
            await browser.close()
            if client is not None:
                await client.close()
