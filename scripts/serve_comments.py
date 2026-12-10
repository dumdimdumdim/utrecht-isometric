#!/usr/bin/env python3
"""Static server for the painted map with a comments API (review mode).
GET/POST /api/comments  <->  comments/map_comments.json
Usage: python3 scripts/serve_comments.py [port=8133]"""
import json, os, sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, 'comments', 'map_comments.json')
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8133

class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw): super().__init__(*a, directory=ROOT, **kw)
    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache'); super().end_headers()
    def _json(self, code, body):
        b = body.encode(); self.send_response(code)
        self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.startswith('/api/comments'):
            return self._json(200, open(FILE).read() if os.path.exists(FILE) else '[]')
        return super().do_GET()
    def do_POST(self):
        if not self.path.startswith('/api/comments'): return self._json(404, '{}')
        data = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'[]')
        if not isinstance(data, list): return self._json(400, '{}')
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        json.dump(data, open(FILE, 'w'), ensure_ascii=False, indent=1)
        return self._json(200, '{"ok":true}')
    def log_message(self, *a): pass

import socket, threading
class H6(ThreadingHTTPServer): address_family = socket.AF_INET6
try:   # also on ::1, so http://localhost:PORT works when localhost resolves to IPv6
    threading.Thread(target=H6(('::1', PORT), H).serve_forever, daemon=True).start()
except OSError: pass
print(f'http://localhost:{PORT}/painted.html?swept=1', flush=True)
ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
