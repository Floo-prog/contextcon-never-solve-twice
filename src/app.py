"""Zero-dependency web demo: python3 src/app.py  -> http://127.0.0.1:8791"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from memory_agent import Agent, LocalDatapack, demo, demo_live

DP = LocalDatapack()
AGENTS = {n: Agent(n, DP) for n in ("coder", "support", "reviewer")}

PAGE = """<!doctype html><title>Never Solve It Twice</title>
<h1>Never Solve It Twice — shared agent memory</h1>
<p>One datapack, three agents. What one learns, all reuse. Decision traces included.</p>
<button onclick="fetch('/demo').then(r=>r.json()).then(j=>out.textContent=JSON.stringify(j,null,2))">Run demo</button>
<pre id=out></pre>"""

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/demo":
            body, ctype = json.dumps(demo(), indent=2).encode(), "application/json"
        elif self.path == "/live":
            try: body, ctype = json.dumps(demo_live(), indent=2, default=str).encode(), "application/json"
            except Exception as e: body, ctype = json.dumps({"error": str(e)}).encode(), "application/json"
        elif self.path == "/health":
            body, ctype = b'{"ok":true}', "application/json"
        else:
            body, ctype = PAGE.encode(), "text/html"
        self.send_response(200); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    print("http://127.0.0.1:8791")
    HTTPServer(("127.0.0.1", 8791), H).serve_forever()
