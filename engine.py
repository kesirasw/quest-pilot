"""Provider-independent tool execution, bounded evidence and progress tracking."""
import asyncio
from collections import deque
from contextvars import ContextVar
import hashlib
import json
import os
import uuid
from pathlib import Path

from pydantic import ValidationError
from artifacts import digest
from browser_tools import BrowserTools, UNSAFE
from contracts import TOOLS
from policy import allowed
from profiles import limits, profile_context, generic_local
import guest

evidence_root = ContextVar("evidence_root",default=Path("evidence"))
LIMITS = dict(actions=12, tools=40, tokens=100000, seconds=300)
MUTATIONS = {"click", "fill", "select", "navigate", "scroll", "back"}


def totals(events, provider):
    usage = [e for e in events if e["action"] == "usage"]
    def total(key):
        values = [e.get(key) for e in usage]
        return sum(values) if values and None not in values else None
    inputs, outputs, cached = map(total, ("input_tokens", "output_tokens", "cached_tokens"))
    rates = [os.getenv(f"QP_{provider.upper()}_{k}_USD_PER_M") for k in ("INPUT", "OUTPUT", "CACHED")]
    cost = None
    if all(rates[:2]) and inputs is not None and outputs is not None:
        i, o, c = float(rates[0]), float(rates[1]), float(rates[2] or rates[0])
        cost = ((inputs-(cached or 0))*i + outputs*o + (cached or 0)*c)/1e6
    return dict(input_tokens=inputs, output_tokens=outputs, cached_tokens=cached,
                estimated_usd=cost, reasoning_calls=len(usage),
                successful_actions=sum(e.get("changed") is True for e in events),
                failed_actions=sum(e.get("changed") is False for e in events),
                rejected_calls=sum(e["action"] == "rejected" for e in events))


class Engine:
    def __init__(self, page, origin, events, isolated, *, site=None):
        self.site = site
        self.limits = limits(profile_context.get())
        self.page, self.origin, self.events = page, origin, events
        self.controls = BrowserTools(page, generic=isolated or bool(site) or generic_local(origin), permitted=guest.safe_control if site else None)
        self.isolated = isolated
        self.store = evidence_root.get() / uuid.uuid4().hex
        self.store.mkdir(parents=True)
        self.actions = self.calls = self.stalls = 0
        self.current = self.result = None
        self.states = []
        self.steps = []
        self.recent_controls = deque(maxlen=3)
        self.used_refs = set()
        self.goal = ""
        self.stop = asyncio.Event()
        self.lock = asyncio.Lock()

    def end(self, reason, **report):
        if not self.result:
            self.result = dict(termination=reason, **report)
            self.stop.set()

    def reject(self, name, reason, args=None):
        # Never persist arbitrary argument values or unknown field names.
        safe = {"ref", "value", "operation", "action", "direction", "goal", "url", "evidence"}
        keys = sorted(safe.intersection(args)) if isinstance(args, dict) else []
        # Keep only finite vocabulary values, never free text, URLs or entered data.
        safe_values = {k:args[k] for k in keys if k in {"action","operation","direction"}
                       and isinstance(args[k],str) and args[k] in (*TOOLS,"interact","up","down")}
        self.events.append(dict(action="rejected", tool=name if name in TOOLS else "unknown",
                                fields=keys, arguments=safe_values, error=reason))
        self.stall()
        return {"error": reason}

    def stall(self):
        self.stalls += 1
        if self.stalls >= 3:
            self.end("no_progress")

    async def capture(self, number):
        if not self.isolated and not self.site and not generic_local(self.origin):
            return {"error": "Screenshots restricted to isolated synthetic pages"}
        path = self.store / f"{number}.png"
        await self.page.screenshot(path=str(path), full_page=not self.site, timeout=4000)
        self.states[number-1]["screenshot"] = path.as_posix()
        self.states[number-1]["screenshot_sha256"] = digest(path)
        return {"captured": number}

    async def snapshot(self):
        page = self.page
        if not allowed(page.url, self.origin):
            raise RuntimeError("Outside permitted origin")
        links = await page.locator("a[href]:visible").evaluate_all(
            "(a)=>a.slice(0,40).map(e=>({text:e.innerText.slice(0,100),url:e.href}))")
        links = [x for x in links if allowed(x["url"], self.origin)
                 and len(x["url"]) <= 500 and not UNSAFE.search(x["text"])]
        if self.site:
            links = [dict(text=x["text"], url=url) for x in links
                     if (url := guest.link(self.site, x["url"]))]
        controls = await self.controls.observe()
        text = (await page.locator("body").inner_text(timeout=4000))[:4000]
        state = dict(url=page.url, text=text, links=links, controls=controls,
                     scroll=await page.evaluate("Math.round(scrollY)"))
        stable = [dict(c, ref=None) for c in controls]
        digest = hashlib.sha256(json.dumps(dict(state, controls=stable)).encode()).hexdigest()
        number = len(self.states)+1
        record = dict(action="observe", evidence=number, text=text, url=page.url,
                      state=digest, step=len(self.steps))
        self.events.append(record)
        self.states.append(record)
        if self.current and self.current["url"]==page.url:
            self.recent_controls.append(self.current["controls"])
        else:
            self.recent_controls.clear()
        self.current = dict(state, evidence=number)
        (self.store/f"{number}.json").write_text(json.dumps(self.current), encoding="utf-8")
        return digest

    def view(self, previous=None):
        view = dict(self.current)
        if previous and previous["url"] == view["url"]:
            old = previous["text"].splitlines()
            new = view["text"].splitlines()
            delta = {"added":[s for s in new if s not in old], "removed":[s for s in old if s not in new]}
            if len(json.dumps(delta)) < len(view["text"]):
                view.pop("text")
                view["delta"] = delta
        view["actions_remaining"] = max(0,self.limits["actions"]-self.actions)
        view["tools_remaining"] = max(0,self.limits["tools"]-self.calls)
        return view

    async def perform(self, name, args):
        if name in {"click", "fill", "select"}:
            if args.get("ref") not in {c["ref"] for c in self.current["controls"]}:
                return {"error":"Stale reference. Choose a current control."}
            return await self.controls.act(dict(args, operation=name))
        if name == "navigate":
            if args["url"] not in [link["url"] for link in self.current["links"]]:
                return {"error": "Choose a displayed authorised link URL"}
            await self.page.goto(args["url"], timeout=8000)
        elif name == "back":
            await self.page.go_back(timeout=8000)
        elif name == "scroll":
            await self.page.evaluate("d=>window.scrollBy(0,d*innerHeight*.8)", 1 if args["direction"]=="down" else -1)
        return {"operation": name}

    def recover(self, ref, name):
        """Only remap unique, unconsumed, continuously unchanged controls on the same URL."""
        history = [*self.recent_controls, self.current["controls"]]
        for index, controls in enumerate(history[:-1]):
            source = next((c for c in controls if c["ref"]==ref),None)
            if not source or source["operation"] != name:
                continue
            for snapshot in history[index:]:
                matches = [c for c in snapshot if dict(c,ref=None)==dict(source,ref=None)]
                if len(matches)!=1 or matches[0]["ref"] in self.used_refs:
                    return None
            return matches[0]
        return None

    async def action(self, name, args):
        if self.actions >= self.limits["actions"]:
            self.end("action_budget")
            return {"error": "Action limit reached"}
        self.actions += 1
        before, digest = self.current, self.states[-1]["state"]
        target = next((c for c in before["controls"] if c["ref"] == args.get("ref")), None)
        if (self.isolated or self.site) and name in {"click","fill","select"} and not target:
            target = self.recover(args["ref"],name)
            if target:
                self.used_refs.add(args["ref"])
                args = dict(args,ref=target["ref"])
                self.events.append(dict(action="ref_recovered",tool=name))
        if target:
            self.used_refs.add(target["ref"])
        result = await self.perform(name, args)
        if "error" not in result:
            await self.page.wait_for_timeout(120)
            # Wait for explicit asynchronous work and cap the wait for a stuck page.
            busy = self.page.locator('[aria-busy="true"]:visible')
            if await busy.count():
                from playwright.async_api import TimeoutError as BrowserTimeout
                try:
                    await busy.first.wait_for(state="hidden", timeout=2500)
                except BrowserTimeout:
                    result["error"] = "Page is still busy. Observe again before retrying."
        if self.site and name != "scroll":
            await guest.settle(self.page)
        self.steps.append((name, args, target, digest))
        changed = await self.snapshot() != digest and "error" not in result
        if self.states[-1]["state"] == digest:
            self.steps.pop()
            self.states[-1]["step"] = len(self.steps)
        if changed:
            self.stalls = 0
            if self.isolated or self.site or generic_local(self.origin):
                await self.capture(len(self.states))
        else:
            self.stall()
            result.setdefault("error", "No verified change. Check current state or try a different route.")
        self.events.append(dict(action=name, goal=self.goal, result=result, changed=changed,
                                ref=target.get("ref") if target else None,
                                before=before["evidence"], after=self.current["evidence"]))
        return dict(result, changed=changed, observation=self.view(before))

    async def invoke(self, name, raw):
        async with self.lock:
            if self.result:
                return {"error":"Patrol ended"}
            self.calls += 1
            if self.calls > self.limits["tools"]:
                self.end("call_budget")
                return {"error":"Tool limit reached"}
            if name not in TOOLS:
                return self.reject(name, "Use a listed browser tool", raw)
            try:
                args = TOOLS[name].model_validate(raw).model_dump()
            except ValidationError:
                return self.reject(name, "Check required fields and types for "+name, raw)
            self.goal = args.get("goal") or self.goal
            if name == "observe":
                before = self.current
                digest = await self.snapshot()
                if self.isolated or self.site or generic_local(self.origin):
                    await self.capture(len(self.states))
                if before and digest == self.states[-2]["state"]:
                    self.stall()
                return self.view(None if args["full"] else before)
            if not self.current:
                return self.reject(name, "Observe first")
            if name == "finish":
                if any(max(f["evidence"],f["basis_evidence"] or 0)>len(self.states) for f in args["findings"]):
                    return self.reject(name, "Each finding needs a recorded observation number")
                if args["evidence"] > len(self.states):
                    return self.reject(name, "Cite a recorded observation number")
                self.end("finished", **args)
                return {"finished":True}
            if name == "retrieve":
                n = args["evidence"]
                if n > len(self.states):
                    return self.reject(name, "Unknown observation")
                return {"historical_text":self.states[n-1]["text"][:2000], "evidence":n}
            if name == "screenshot":
                return await self.capture(len(self.states))
            if name == "batch":
                original = self.current["controls"]
                edits = args["edits"]
                if len(set(x["ref"] for x in edits)) != len(edits):
                    return self.reject(name, "Use distinct fields")
                for edit in edits:
                    source = next((c for c in original if c["ref"]==edit["ref"]), None)
                    matches = [c for c in self.current["controls"] if source and c["operation"]=="fill"
                               and c["label"]==source["label"] and c.get("value")==source.get("value")]
                    if len(matches)!=1:
                        return self.reject(name, "Ambiguous or changed field. Observe again.")
                    result = await self.action("fill", dict(edit,ref=matches[0]["ref"]))
                    if not result.get("changed") or self.result or structure(original)!=structure(self.current["controls"]):
                        return result
                return result
            return await self.action(name, args)


def structure(controls):
    return [(c["operation"],c["label"],c.get("options")) for c in controls]
