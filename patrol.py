import asyncio
from pathlib import Path
from agents import Agent, Runner, function_tool
from playwright.async_api import async_playwright
from policy import allowed

async def patrol(origin, events):
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            context = await browser.new_context(service_workers="block", accept_downloads=False)
            async def route(r):
                if r.request.method == "GET" and allowed(r.request.url, origin):
                    await r.continue_()
                else:
                    await r.abort()
            await context.route("**/*", route)
            page = await context.new_page()
            await page.goto(origin, timeout=15000)
            @function_tool
            async def observe() -> str:
                """Read visible page text and available links."""
                links = await page.locator("a[href]").evaluate_all("(els) => els.slice(0,80).map(e=>({text:e.innerText,url:e.href}))")
                events.append({"action":"observe","url":page.url})
                return str({"url":page.url,"text":(await page.locator("body").inner_text())[:8000],"links":[l for l in links if allowed(l["url"],origin)]})[:12000]
            @function_tool
            async def navigate(url: str) -> str:
                """Visit an authorised link."""
                if not allowed(url, origin):
                    return "Blocked by origin policy"
                await page.goto(url, timeout=15000)
                events.append({"action":"navigate","url":page.url})
                return "Navigation completed. Observe the page."
            agent = Agent(name="Customer patrol", instructions=Path("prompts/customer.md").read_text(), tools=[observe,navigate])
            result = await asyncio.wait_for(Runner.run(agent,"Explore this application as a customer.",max_turns=12), timeout=120)
            return str(result.final_output)
        finally:
            await browser.close()
