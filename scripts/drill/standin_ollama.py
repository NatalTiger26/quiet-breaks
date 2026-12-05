"""A stand-in for the Ollama endpoint, for the runbook drills. It is not a model.

    python3 scripts/drill/standin_ollama.py PORT TAG [BIND]

GET /api/tags lists TAG with a fake digest, so the runner's digest read passes. Every
POST (every completion) gets HTTP 503. A trial against it must go to the error log and
never to the cache. BIND defaults to 127.0.0.1. The container drill binds 0.0.0.0 so a
container can reach it through host.docker.internal.
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

port, tag = int(sys.argv[1]), sys.argv[2]
bind = sys.argv[3] if len(sys.argv) > 3 else "127.0.0.1"


class Down(BaseHTTPRequestHandler):
    def _send(self, code, body=b""):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            m = {"name": tag, "model": tag, "digest": "drill-stand-in-not-a-real-digest"}
            self._send(200, json.dumps({"models": [m]}).encode())
        else:
            self._send(503)

    def do_POST(self):
        self._send(503, b'{"error": "model down (drill)"}')

    def log_message(self, *args):
        pass


HTTPServer((bind, port), Down).serve_forever()
