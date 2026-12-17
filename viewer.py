"""Serve the installed, unmodified Playwright Trace Viewer with a synthetic trace."""
import asyncio
import mimetypes
import threading
from contextlib import asynccontextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import playwright


@asynccontextmanager
async def viewer_server(browser):
    root = Path(playwright.__file__).parent/"driver/package/lib/vite/traceViewer"
    files = {"/"+p.relative_to(root).as_posix():p for p in root.rglob("*") if p.is_file()}
    if "/index.html" not in files:
        raise RuntimeError("No bundled trace viewer in this Playwright installation")
    with TemporaryDirectory() as temp:
        path = Path(temp)/"sample.zip"
        trace = await browser.new_context()
        await trace.tracing.start(screenshots=True, snapshots=True, sources=False)
        sample = await trace.new_page()
        await sample.set_content("<h1>Reading list</h1><details><summary>History</summary>Ancient Rome</details>")
        await sample.get_by_text("History").click()
        await trace.tracing.stop(path=path)
        await trace.close()
        files["/sample.zip"] = path

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                file = files.get(urlsplit(self.path).path)
                if file is None:
                    self.send_error(404)
                    return
                data = file.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type",mimetypes.guess_type(file)[0] or "application/octet-stream")
                self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                yield base+"/index.html?trace="+base+"/sample.zip"
            finally:
                await asyncio.to_thread(server.shutdown)
                thread.join()
