"""Real local dashboard, authenticated API and worker integration with no model calls."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

from playwright.sync_api import sync_playwright
import pytest
import uvicorn

from access import provision
from app import app


def test_chromium_separate_worker(tmp_path,monkeypatch):
    with sync_playwright() as pw:
        if not Path(pw.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium")
        users = tmp_path/"users.json"
        key = tmp_path/"operator.key"
        provision(users,"piper","lab","operator",key)
        monkeypatch.setenv("QP_DATA_DIR",str(tmp_path/"data"))
        monkeypatch.setenv("QP_USERS_FILE",str(users))
        monkeypatch.setenv("QP_EMBED_WORKER","0")
        monkeypatch.delenv("QP_PUBLIC_ORIGIN",raising=False)
        monkeypatch.delenv("QP_PROVIDERS",raising=False)
        sock = socket.socket()
        sock.bind(("127.0.0.1",0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app,log_level="error"))
        thread = threading.Thread(target=server.run,kwargs=dict(sockets=[sock]),daemon=True)
        thread.start()
        proc = subprocess.Popen([sys.executable,"-m","worker"],env={
            k:v for k,v in os.environ.items() if k not in {"OPENAI_API_KEY","QP_COPILOT_TOKEN"}})
        try:
            deadline=time.monotonic()+30
            while not server.started or not app.state.store.ready():
                assert time.monotonic()<deadline and proc.poll() is None
                time.sleep(.1)
            browser=pw.chromium.launch()
            page=browser.new_page(http_credentials={"username":"piper","password":key.read_text()})
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(url)
            page.locator("#domain").select_option("travel")
            page.locator("#start").click()
            page.locator('.completed').nth(1).wait_for(timeout=60000)
            assert page.locator("#rows").inner_text().count("travel /")==2
            page.locator("summary").first.click()
            link=page.locator("details[open] a").first.get_attribute("href")
            assert page.request.get(url+link).status==200
            assert "lab / piper / operator" in page.locator("#identity").inner_text()
            assert not errors
            browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            server.should_exit=True
            thread.join(8)
            sock.close()
