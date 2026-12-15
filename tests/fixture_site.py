"""Synthetic dealership served on loopback. Records POSTs; contacts nobody.

Run by hand with: python tests/fixture_site.py
"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

PAGES = Path(__file__).parent / "fixtures" / "standard"
ROUTES = {
    "/": "index.html",
    "/new-inventory": "new-inventory.html",
    "/new/2026-example-roadster-1": "vehicle.html",
    "/new/2026-example-wagon-2": "vehicle.html",
    "/receipt": "receipt.html",
}


class FixtureSite:
    def __init__(self, port=0):
        self.submissions = []
        # path -> (status, headers, body); lets a test define one-off responses.
        self.overrides = {}
        self.release = threading.Event()  # unblocks /hang at shutdown
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/hang":
                    site.release.wait(30)
                    return
                if self.path in site.overrides:
                    self._send(*site.overrides[self.path])
                elif self.path in ROUTES:
                    self._send(200, {}, (PAGES / ROUTES[self.path]).read_text())
                else:
                    self._send(404, {}, "<h1>Not found</h1>")

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.path != "/inquiry":
                    self._send(404, {}, "")
                    return
                site.submissions.append({k: v[0] for k, v in parse_qs(body.decode()).items()})
                self._send(303, {"Location": "/receipt"}, "")

            def _send(self, status, headers, body):
                data = body.encode()
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


if __name__ == "__main__":
    with FixtureSite(port=8765) as site:
        print(f"Fixture dealership at {site.url} (Ctrl-C to stop)")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
