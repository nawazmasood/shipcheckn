"""Demo site server. Serves a deliberately defective site, and a fixed version you can switch to for the retest demo.

  python demo/serve.py            -> http://localhost:8000  (broken)
  http://localhost:8000/__fix     -> switch to the fixed version
  http://localhost:8000/__break   -> switch back

Scan it with SHIPCHECK_ALLOW_PRIVATE=1 (localhost is blocked by default).
"""
import http.server
import socketserver
from pathlib import Path

ROOT = Path(__file__).parent / "sample_website"
state = {"mode": "broken"}
SECURE_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()", "X-Frame-Options": "SAMEORIGIN",
}


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT / state["mode"]), **kw)

    def do_GET(self):
        if self.path in ("/__fix", "/__break"):
            state["mode"] = "fixed" if self.path == "/__fix" else "broken"
            self.send_response(200); self.send_header("Content-Type", "text/plain"); self.end_headers()
            self.wfile.write(f"mode = {state['mode']}\n".encode()); return
        self.directory = str(ROOT / state["mode"])
        super().do_GET()

    def end_headers(self):
        if state["mode"] == "fixed":
            for k, v in SECURE_HEADERS.items():
                self.send_header(k, v)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", 8000), Handler) as s:
        print("Demo site on http://localhost:8000  (mode: broken). Visit /__fix to repair it.")
        s.serve_forever()
