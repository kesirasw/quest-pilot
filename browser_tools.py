"""Semantic control discovery and deterministic execution on synthetic pages."""
import re

META = r"""e => {
 const tag=e.tagName.toLowerCase(), type=e.type||'';
 const byId=(e.getAttribute('aria-labelledby')||'').split(/\s+/)
    .map(id=>document.getElementById(id)?.innerText).filter(Boolean).join(' ');
 const associated=e.labels?.[0]?.cloneNode(true);
 associated?.querySelectorAll('select,input,textarea').forEach(x=>x.remove());
 const label=(byId||e.getAttribute('aria-label')||associated?.textContent||
    e.innerText||e.placeholder||e.title||'').trim().slice(0,120);
 return {tag,type,label,role:e.getAttribute('role')||'',form:!!e.form,
    disabled:!!e.disabled||!!e.readOnly||e.matches('[aria-disabled=true]'),
    options:tag==='select'?Array.from(e.options).slice(0,30)
      .map(o=>({value:o.value.slice(0,120),label:o.text.slice(0,120)})):[]}
}"""
UNSAFE = re.compile(r"\b(pay|purchase|order now|place order|checkout|subscribe|delete|send|submit|upload|select file|sign up|buy now|confirm booking)\b", re.I)


def operation(meta):
    tag, kind = meta["tag"], meta["type"]
    if meta.get("disabled") or UNSAFE.search(meta.get("label", "")):
        return None
    if tag == "textarea" or (tag == "input" and kind in {"text", "search", "number", "date", "month", "time"}):
        return "fill"
    if tag == "input" and kind in {"checkbox","radio"} and not meta.get("form"):
        return "click"
    if tag == "select":
        return "select"
    if tag == "button" and (kind == "button" or (kind == "submit" and meta.get("form") is False)):
        return "click"
    if tag in {"div", "span"} and meta.get("role") in {"button","tab"}:
        return "click"


class BrowserTools:
    def __init__(self, page, generic=False, permitted=None):
        self.permitted = permitted
        self.page, self.generic = page, generic
        self.refs = {}
        self.serial = 0

    async def observe(self):
        selector = ("button,input,select,textarea,[role=button],[role=tab]" if self.generic else '[data-qp-safe="true"]')
        modal = self.page.locator("dialog:modal, [role=dialog][aria-modal=true]:visible")
        scope = modal.last if await modal.count() else self.page
        handles = await scope.locator(selector).element_handles()
        current, result = {}, []
        for el in handles[:120]:
            if len(result) == 40:
                break
            if not await el.is_visible() or not await el.is_enabled():
                continue
            m = await el.evaluate(META)
            op = operation(m)
            if not op or not m["label"] or (self.permitted and not self.permitted(m, op)):
                continue
            self.serial += 1
            ref = str(self.serial)
            current[ref] = (el, m)
            item = dict(ref=ref, operation=op, label=m["label"])
            if m["type"] in {"checkbox","radio"}:
                item.update(kind=m["type"],checked=await el.is_checked())
            if m["options"]:
                item["options"] = m["options"]
            if self.generic and op in {"fill", "select"}:
                item["value"] = (await el.input_value())[:120]
            result.append(item)
        self.refs = current
        return result

    async def resolve(self, ref, op):
        entry = self.refs.get(ref)
        if not entry or operation(entry[1]) != op:
            return None
        el, original = entry
        if await el.evaluate("e=>e.isConnected"):
            if await el.evaluate(META) != original:
                return None
            if not self.generic and not await el.evaluate("e=>e.dataset.qpSafe==='true'"):
                return None
            return el, original
        # Recover only an exact unique semantic match on the same document.
        if not self.generic or not original["label"]:
            return None
        candidates = []
        for candidate in (await self.page.locator("input,select,textarea,button,[role=button],[role=tab]").element_handles())[:120]:
            if await candidate.is_visible() and await candidate.evaluate(META) == original:
                candidates.append(candidate)
        if len(candidates) == 1:
            return candidates[0], original

    async def act(self, d):
        op = d["operation"]
        try:
            matched = await self.resolve(d["ref"], op)
            if not matched:
                return {"error": "Stale or incompatible ref. Use the refreshed controls."}
            el, m = matched
            value = d.get("value", "")
            if len(value) > 120:
                return {"error": "Use at most 120 characters"}
            if op == "fill":
                await el.fill(value, timeout=2500)
            elif op == "select":
                if not any(x["value"] == value for x in m["options"]):
                    return {"error": "Choose an exact displayed option value"}
                await el.select_option(value=value, timeout=2500)
            else:
                await el.click(timeout=2500)
            if op in {"fill", "select"} and await el.input_value(timeout=1500) != value:
                return {"error": "Value did not persist. Inspect refreshed controls."}
            return dict(operation=op, label=m["label"], url=self.page.url)
        except Exception as exc:
            return {"error": type(exc).__name__ + ". Inspect current controls before retrying."}
        finally:
            self.refs = {}
