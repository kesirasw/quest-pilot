"""Opt-in public demo browsing. Paths govern access, never the agent's journey."""
import json
import os
import re
from urllib.parse import urlsplit

from policy import allowed

SITES = {
    "AutomationExercise": "https://automationexercise.com/",
    "DemoBlaze": "https://www.demoblaze.com/",
    "Toolshop": "https://practicesoftwaretesting.com/",
    "RestfulBooker": "https://automationintesting.online/",
    "ParaBank": "https://parabank.parasoft.com/parabank/index.htm",
}
PAGES = {
    "AutomationExercise": r"/|/products|/product_details/\d+|/category_products/\d+|/brand_products/[\w%.-]+",
    "DemoBlaze": r"/|/index.html|/prod.html\?idp_=\d+",
    "Toolshop": r"/|/product/[\w-]+|/category/[\w/-]+",
    "RestfulBooker": r"/|/reservation/\d+",
    "ParaBank": r"/parabank/(index|about|services|sitemap)\.htm",
}


def registry(tenant):
    if not tenant or tenant != os.getenv("QP_GUEST_TENANT"):
        return {}
    keys = os.getenv("QP_GUEST_SITES", "").split(",")
    return {k: v for k, v in SITES.items() if k in keys}


def link(site, url):
    if not allowed(url, SITES[site]):
        return None
    parts = urlsplit(url)
    path = parts.path
    if site == "ParaBank":
        path = re.sub(r";jsessionid=[A-Za-z0-9.-]+$", "", path, flags=re.I)
    if not re.fullmatch(PAGES[site], path + ("?" + parts.query if parts.query else "")):
        return None
    return parts._replace(path=path).geturl()


def permitted(site, method, url, kind, body=None):
    if kind == "document":
        return method == "GET" and link(site, url) == url
    if site == "DemoBlaze":
        if url == "https://api.demoblaze.com/entries":
            return method in ("GET", "OPTIONS")
        if url == "https://api.demoblaze.com/view":
            if method == "OPTIONS":
                return True
            try:
                data = json.loads(body or "")
                return (method == "POST" and isinstance(data, dict) and set(data) == {"id"}
                        and str(data["id"]).isdigit())
            except ValueError:
                return False
    path = urlsplit(url).path
    if site == "Toolshop" and allowed(url, "https://api.practicesoftwaretesting.com"):
        if method == "QUERY":
            return path == "/products"
        return method in ("OPTIONS", "GET") and bool(re.fullmatch(
            r"/(products(/[\w-]+)?|categories(/tree)?|brands|product-specs/names)", path))
    if method != "GET" or not allowed(url, SITES[site]):
        return False
    if kind in ("stylesheet", "image", "script", "font", "media"):
        return bool(re.search(r"\.(css|jpe?g|png|ico|gif|svg|webp|avif|js|mjs|woff2?|ttf|mp4)$", path, re.I))
    return (site == "DemoBlaze" and path == "/config.json" or
            site == "Toolshop" and bool(re.fullmatch(r"/assets/i18n/[\w-]+\.json", path)) or
            site == "RestfulBooker" and bool(re.fullmatch(r"/ui-api/(branding|room(/\d+)?|report/room/\d+)", path)))


def safe_control(meta, op):
    label = meta["label"]
    if op == "fill":
        return bool(re.search(r"\b(search|filter)\b", label, re.I))
    if op == "select":
        return bool(re.search(r"\b(sort|filter|category|price|brand)\b", label, re.I))
    return bool(re.fullmatch(r"(search|filter|next|previous|show more|categories|details|view product|rooms|amenities)", label, re.I))


async def open_guest(browser, site):
    context = await browser.new_context(service_workers="block", accept_downloads=False)
    page = await context.new_page()
    page.set_default_timeout(5000)

    async def intercept(route):
        q = route.request
        if (q.resource_type == "document" and q.frame != page.main_frame or
                not permitted(site, q.method, q.url, q.resource_type,
                              q.post_data if q.method == "POST" else None)):
            return await route.abort()
        try:
            response = await route.fetch(max_redirects=0, timeout=15000)
            if 300 <= response.status < 400:
                return await route.abort()
            await route.fulfill(response=response)
        except Exception:
            await route.abort()

    await context.route_web_socket("**/*", lambda socket: socket.close())
    await context.route("**/*", intercept)
    response = await page.goto(SITES[site], wait_until="domcontentloaded", timeout=25000)
    if not response or not response.ok:
        raise RuntimeError("Guest site unavailable")
    await settle(page)
    return page


async def settle(page):
    from playwright.async_api import TimeoutError
    try:
        await page.wait_for_load_state("networkidle", timeout=6500)
    except TimeoutError:
        pass


# Only the evaluator knows the detail-page shapes. The planner sees one objective.
DETAILS = {
    "DemoBlaze": r"/prod\.html\?idp_=\d+",
    "AutomationExercise": r"/product_details/\d+",
    "Toolshop": r"/product/[\w-]+",
}
COMPARE = """ Compare exactly two distinct products at different prices. Visit both
product detail pages using visible links. Choose the cheaper product. In finish,
set evidence to the observation number of the cheaper detail page, even if it
was visited first. Start report with two lines, cheaper first, copying each
product name and displayed currency and price exactly. Format each line as
#NUMBER | PRODUCT NAME | PRICE
Then explain your choice. If unable to verify both prices, report partial."""


def compare_prices(site, result, events):
    """Check the structured recommendation against saved detail observations."""
    from decimal import Decimal
    prices = []
    seen = set()
    states = {e["evidence"]: e for e in events if e.get("action") == "observe"}
    lines = result.get("report", "").strip().splitlines()
    if len(lines) < 2:
        return "Two product citations required"
    for line in lines[:2]:
        match = re.fullmatch(r"#(\d{1,6})\s*\|\s*([^|]+?)\s*\|\s*(.+)", line.strip())
        if not match:
            return "Expected #observation | product | price"
        number, name, price = match.groups()
        state = states.get(int(number))
        if not state or not state.get("screenshot") or not state.get("screenshot_sha256"):
            return "Missing screenshot for a cited observation"
        url = state["url"].split("#")[0]
        if not link(site, url) or not re.fullmatch(DETAILS[site], url[len(SITES[site])-1:]):
            return "Cite a product detail page"
        if url in seen or name.casefold() in seen:
            return "Two distinct products required"
        seen.update((url, name.casefold()))
        rows = [s.strip() for s in state["text"].splitlines() if s.strip()]
        money = re.compile(r"(\$|Rs\.)\s*(\d+(?:\.\d{1,2})?)(?:\s+\*includes tax)?", re.I)
        amounts = [(i, money.fullmatch(s)) for i,s in enumerate(rows) if money.fullmatch(s)]
        if len(amounts) != 1:
            return "No unambiguous detail price"
        i, amount = amounts[0]
        # The two catalogues with category metadata place it between title and price.
        offset = 1 if site == "DemoBlaze" else 2
        if i < offset or name != rows[i-offset] or price != rows[i].split("*")[0].strip():
            return "Product or price differs from the cited page"
        prices.append((int(number),amount[1],Decimal(amount[2])))
    if prices[0][1] != prices[1][1] or prices[0][2] >= prices[1][2]:
        return "Expected comparable prices with the cheaper item first"
    if result.get("evidence") != prices[0][0]:
        return "Final evidence must select the cheaper item"
    return None
