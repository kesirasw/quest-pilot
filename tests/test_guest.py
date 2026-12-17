import asyncio
import httpx

from access import provision
from app import app
from guest import link, permitted, registry, safe_control
from worker import process


def test_guest_boundary(monkeypatch):
    monkeypatch.delenv("QP_GUEST_TENANT", raising=False)
    assert not registry("local")
    assert link("ParaBank","https://parabank.parasoft.com/parabank/services.htm;jsessionid=abc").endswith("/services.htm")
    assert not link("ParaBank","https://parabank.parasoft.com/parabank/admin.htm")
    assert not link("DemoBlaze","https://www.demoblaze.com.evil.invalid/index.html")
    assert not link("DemoBlaze","https://www.demoblaze.com/cart.html")
    assert not permitted("Toolshop","POST","https://api.practicesoftwaretesting.com/users","fetch")
    assert permitted("Toolshop","QUERY","https://api.practicesoftwaretesting.com/products","fetch")
    assert permitted("DemoBlaze","POST","https://api.demoblaze.com/view","xhr",'{"id":"4"}')
    assert not permitted("DemoBlaze","POST","https://api.demoblaze.com/view","xhr",'{"id":"4","extra":1}')
    assert not permitted("DemoBlaze","POST","https://api.demoblaze.com/addtocart","xhr")
    assert not safe_control({"label":"Book now"},"click")
    assert safe_control({"label":"Search products"},"fill")


def test_guest_dispatch_and_revocation(tmp_path,monkeypatch):
    users = tmp_path/"users.json"
    for k,v in dict(USERS_FILE=users,DATA_DIR=tmp_path/"data",EMBED_WORKER="0",
                    GUEST_TENANT="local",GUEST_SITES="Toolshop",PROVIDERS="copilot").items():
        monkeypatch.setenv("QP_"+k,str(v))
    auth = {}
    for name,tenant,role in [("alice","local","operator"),("bob","other","admin"),("reader","local","viewer")]:
        key = tmp_path/name
        provision(users,name,tenant,role,key)
        auth[name] = (name,key.read_text())

    async def check():
        async with app.router.lifespan_context(app):
            store = app.state.store
            store.claim("test")
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                    base_url="http://localhost",headers={"X-QuestPilot":"1","Idempotency-Key":"guest-request-1"}) as client:
                for name in ["bob","reader"]:
                    assert (await client.post("/guest/Toolshop",auth=auth[name])).status_code==403
                assert (await client.post("/guest/ParaBank",auth=auth["alice"])).status_code==403
                assert (await client.post("/guest/Toolshop",auth=auth["alice"])).status_code==202
                assert (await client.post("/guest/Toolshop?compare=true",auth=auth["alice"])).status_code==409
                claim = store.claim("test")
                assert claim[1]["domain"]=="Toolshop" and claim[2] is None
                monkeypatch.delenv("QP_GUEST_SITES")
                await process(store,"test",claim)
                assert store.history("local")[0]["classification"]=="policy_denied"
    asyncio.run(check())


def test_price_evidence():
    from guest import compare_prices
    def state(n, name, price):
        return dict(action="observe", evidence=n, screenshot="image", screenshot_sha256="digest",
                    url=f"https://www.demoblaze.com/prod.html?idp_={n}",
                    text=f"Home\n{name}\n{price} *includes tax\nProduct description")
    a = state(2, "Phone", "$360")
    b = state(4, "Laptop", "$790")
    report = "#2 | Phone | $360\n#4 | Laptop | $790"
    def check(text=report, evidence=2, second=b):
        return compare_prices("DemoBlaze", dict(report=text,evidence=evidence),[a,second])
    assert check() is None
    assert check(evidence=4)
    assert check(report.replace("790","78"))
    assert check(report.replace("Laptop","Home"))
    assert check(report.replace("#4","#2"))
    assert check(second=dict(b,url=a["url"]+"#other"))
    assert check(second=dict(b,screenshot=None))
    assert check(second=dict(b,url="https://www.demoblaze.com/"))
    assert check("#4 | Laptop | $790\n#2 | Phone | $360",4)
    assert check(report.replace("$790","Rs. 790"),second=state(4,"Laptop","Rs. 790"))


def test_comparison_with_product_category():
    from guest import compare_prices, SITES
    for site,path,unit in [("AutomationExercise","product_details/","Rs. "),("Toolshop","product/","$")]:
        events = [dict(action="observe", evidence=i, screenshot="image", screenshot_sha256="digest",
                       url=SITES[site]+path+str(i),text=f"Product {i}\n\nCategory label\n{unit}{i}.50")
                  for i in (1,2)]
        result = dict(evidence=1,report=f"#1 | Product 1 | {unit}1.50\n#2 | Product 2 | {unit}2.50")
        assert compare_prices(site,result,events) is None
