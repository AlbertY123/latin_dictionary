"""Web server for the Latin dictionary.

Runs on the Python standard library only -- no external packages.

    python app.py                # serve on http://localhost:8000
    python app.py 8080           # choose a port

Endpoints:
    GET  /                       the search page
    GET  /api/lookup?q=WORD&dir=la   Latin -> English (morphological analysis)
    GET  /api/lookup?q=WORD&dir=en   English -> Latin (meaning search)
"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from latindict.analyzer import Analyzer
from latindict.render import render_all, render_lexeme

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

print("Loading dictionary ...", flush=True)
ANALYZER = Analyzer()
print(f"Ready: {len(ANALYZER.lx.lexemes):,} entries.", flush=True)


def lookup(query: str, direction: str) -> dict:
    query = (query or "").strip()
    if not query:
        return {"query": query, "direction": direction, "entries": []}
    if direction == "en":
        lexes = ANALYZER.search_english(query)
        entries = [render_lexeme(ANALYZER, lx) for lx in lexes]
    else:
        direction = "la"
        results = ANALYZER.analyze(query)
        entries = render_all(ANALYZER, results)
    return {"query": query, "direction": direction, "entries": entries}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, content_type):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path, content_type):
        try:
            with open(path, "rb") as f:
                self._send(200, f.read(), content_type)
        except OSError:
            self._send(404, "Not found", "text/plain; charset=utf-8")

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path

        if route in ("/", "/index.html"):
            self._send_file(os.path.join(WEB_DIR, "index.html"),
                            "text/html; charset=utf-8")
            return

        if route == "/api/lookup":
            params = parse_qs(parsed.query)
            q = params.get("q", [""])[0]
            direction = params.get("dir", ["la"])[0]
            try:
                data = lookup(q, direction)
                self._send(200, json.dumps(data, ensure_ascii=False),
                           "application/json; charset=utf-8")
            except Exception as exc:  # never crash the request
                self._send(500, json.dumps({"error": str(exc)}),
                           "application/json; charset=utf-8")
            return

        # Static assets under web/
        safe = os.path.normpath(route).lstrip("/\\")
        candidate = os.path.join(WEB_DIR, safe)
        if os.path.isfile(candidate):
            ext = os.path.splitext(candidate)[1]
            ctype = {".css": "text/css", ".js": "text/javascript",
                     ".html": "text/html; charset=utf-8"}.get(
                ext, "application/octet-stream")
            self._send_file(candidate, ctype)
            return

        self._send(404, "Not found", "text/plain; charset=utf-8")

    def log_message(self, *args):
        pass  # quiet


def main():
    # Host/port: cloud platforms (Render, etc.) inject the port via $PORT and
    # require binding to 0.0.0.0.  Locally you can override with an argument.
    port = int(os.environ.get("PORT", sys.argv[1] if len(sys.argv) > 1 else 8000))
    host = os.environ.get("HOST", "0.0.0.0")
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Serving on http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
