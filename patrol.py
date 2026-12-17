import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
import os

import guest
from viewer import viewer_server
from playwright.async_api import async_playwright

from benchmark import ORIGIN
from engine import Engine, LIMITS, totals
from policy import allowed, local_target
from providers import run_agent
from profiles import configured_profile, profile_context

VIEWER = "https://viewer.test/index.html"


async def launch(browser, origin, fixture, viewer=False):
    context = await browser.new_context(service_workers="allow" if viewer else "block", accept_downloads=False)

    async def route(r):
        url = r.request.url
        if r.request.method != "GET" or not allowed(url,origin):
            return await r.abort()
        if fixture is not None:
            if url == origin:
                return await r.fulfill(content_type="text/html; charset=utf-8",body=fixture)
            return await r.abort()
        if viewer:
            return await r.continue_()
        # Never follow an unvalidated redirect from a configured origin.
        response = await r.fetch(max_redirects=0,timeout=8000)
        if 300 <= response.status < 400:
            return await r.abort()
        await r.fulfill(response=response)

    async def block_socket(ws):
        await ws.close()

    await context.route_web_socket("**/*", block_socket)
    await context.route("**/*",route)
    page = await context.new_page()
    page.set_default_timeout(4000)
    await page.goto(origin,timeout=15000)
    if viewer:
        await page.wait_for_timeout(1800)
    return page


async def reproduce(browser, origin, fixture, original):
    """Repeat only locally intercepted actions in a clean context, without an LLM."""
    page = await launch(browser,origin,fixture)
    copy = Engine(page,origin,[],True)
    await copy.snapshot()
    verified = {0: copy.states[0]["state"]}
    for i,(name,args,target,prior) in enumerate(original.steps,1):
        if copy.states[-1]["state"] != prior:
            break
        if target:
            same = [c for c in copy.current["controls"] if dict(c,ref=None)==dict(target,ref=None)]
            if len(same)!=1:
                break
            args = dict(args,ref=same[0]["ref"])
        result = await copy.action(name,args)
        if not result.get("changed"):
            break
        verified[i] = copy.states[-1]["state"]
    for state in original.states:
        state["reproduced"] = verified.get(state["step"]) == state["state"]
        if state["reproduced"]:
            state["replay_path"] = copy.store.as_posix()
            state["replay_screenshot"] = copy.states[state["step"]].get("screenshot")
            state["replay_screenshot_sha256"] = copy.states[state["step"]].get("screenshot_sha256")


async def patrol(origin, events, provider, fixture=None, *, domain='store', compare=False):
    token = profile_context.set(configured_profile(origin, fixture))
    try:
        return await _patrol(origin, events, provider, fixture, domain=domain, compare=compare)
    finally:
        profile_context.reset(token)


async def _patrol(origin, events, provider, fixture=None, *, domain='store', compare=False):
    isolated = fixture is not None or origin == VIEWER
    if fixture is not None and origin not in (ORIGIN,"https://store.test/"):
        raise ValueError("Invalid fixture origin")
    site = domain if not isolated and guest.SITES.get(domain) == origin and domain in guest.registry(os.getenv("QP_GUEST_TENANT")) else None
    if not isolated and not site and (not local_target(origin) or origin!=os.getenv("QP_ALLOWED_ORIGIN")):
        raise ValueError("Use authorised local synthetic origins only")
    objective = Path("prompts/benchmark.md" if fixture is not None else "prompts/customer.md").read_text(encoding="utf-8-sig")
    if site:
        objective += " Browse as an anonymous visitor. Open a public detail or information page via observed links and verify a specific product, room or service. Use only public information. No login, registration, cart, booking, contact or transaction. Report limitations separately from defects."
    if compare:
        if site not in guest.DETAILS:
            raise ValueError("Comparison unavailable")
        objective += guest.COMPARE
    viewer = origin == VIEWER
    async with async_playwright() as pw, AsyncExitStack() as stack:
        env = {k:v for k,v in os.environ.items() if k.upper() in {
            "SYSTEMROOT","WINDIR","TEMP","TMP","TMPDIR","HOME","USERPROFILE","LOCALAPPDATA",
            "APPDATA","PATH","LANG","DISPLAY","XDG_RUNTIME_DIR"}}
        browser = await pw.chromium.launch(env=env)
        try:
            if viewer:
                origin = await stack.enter_async_context(viewer_server(browser))
            page = await guest.open_guest(browser, site) if site else await launch(browser,origin,fixture,viewer)
            engine = Engine(page,origin,events,isolated,site=site)
            if provider == "replay" and fixture is not None:
                from replay import replay
                async def act(d):
                    return await engine.invoke(d["operation"], {k:v for k,v in d.items()
                        if k in {"goal","ref"} or (k=="value" and d["operation"]!="click")})
                async def observe():
                    return engine.current or await engine.invoke("observe",{})
                return await replay(observe,act,events,domain)
            try:
                await asyncio.wait_for(run_agent(provider,engine,objective),engine.limits["seconds"])
            except asyncio.TimeoutError:
                engine.end("timeout")
            result = engine.result
            result.update(profile=profile_context.get(), limits=dict(engine.limits), provider=provider, tool_calls=engine.calls, metrics=totals(events,provider),
                          evidence_path=engine.store.as_posix())
            if fixture is not None and result.get("findings"):
                try:
                    await asyncio.wait_for(reproduce(browser,origin,fixture,engine),45)
                except Exception as exc:
                    events.append(dict(action="reproduction_failed",error=type(exc).__name__))
            return result
        finally:
            await browser.close()
