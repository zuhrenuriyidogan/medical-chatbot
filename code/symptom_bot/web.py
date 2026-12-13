"""Minimal local web UI (standard library only):  python -m symptom_bot --web  ->  http://localhost:8000
Sessions live in memory only and are never written to disk."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .dialogue import Session

SESSIONS: dict = {}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Symptom Navigator</title>
<style>
body{font-family:system-ui,Segoe UI,Arial,sans-serif;background:#f3f6f9;margin:0;color:#1b2733}
.wrap{max-width:720px;margin:0 auto;height:100vh;display:flex;flex-direction:column}
header{padding:14px 18px;background:#0b5c8a;color:#fff}
header h1{margin:0;font-size:18px}header p{margin:4px 0 0;font-size:12.5px;opacity:.9}
#log{flex:1;overflow-y:auto;padding:16px}
.m{max-width:85%;margin:8px 0;padding:10px 13px;border-radius:12px;white-space:pre-wrap;line-height:1.4;font-size:14.5px}
.bot{background:#fff;border:1px solid #d5dde5}.me{background:#0b5c8a;color:#fff;margin-left:auto}
.EMERGENCY{background:#fde8e8;border:2px solid #c0392b;font-weight:600}
.URGENT{background:#fff1e0;border:2px solid #e67e22;font-weight:600}
.SOON{background:#fff9db;border:2px solid #d4ac0d;font-weight:600}
.ROUTINE{background:#e8f6ec;border:2px solid #27ae60;font-weight:600}
form{display:flex;gap:8px;padding:12px;background:#fff;border-top:1px solid #d5dde5}
input{flex:1;padding:11px;border:1px solid #b9c4cf;border-radius:8px;font-size:15px}
button{padding:0 18px;border:0;border-radius:8px;background:#0b5c8a;color:#fff;font-size:15px;cursor:pointer}
</style></head><body><div class="wrap">
<header><h1>Symptom Navigator</h1><p>Navigation aid only - not a diagnosis. In an emergency call 112.</p></header>
<div id="log"></div>
<form id="f"><input id="t" autocomplete="off" placeholder="Type here..." autofocus><button>Send</button></form></div>
<script>
let sid=null;const log=document.getElementById('log');
function add(t,c){const d=document.createElement('div');d.className='m '+c;d.textContent=t;log.appendChild(d);log.scrollTop=log.scrollHeight}
async function send(text){const r=await fetch('/api/message',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({session:sid,text})});const j=await r.json();sid=j.session;
 j.messages.forEach(m=>add(m,m.startsWith('RESULT')?'bot '+j.level:'bot'))}
document.getElementById('f').onsubmit=e=>{e.preventDefault();const i=document.getElementById('t');
 const v=i.value.trim();if(!v)return;add(v,'me');i.value='';send(v)};
send('');
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # keep the console quiet (no patient text in logs)
        pass

    def _send(self, code, body, ctype):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8")
        else:
            self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path != "/api/message":
            return self._send(404, "not found", "text/plain")
        n = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, "bad json", "text/plain")
        sess = SESSIONS.get(req.get("session"))
        text = str(req.get("text", ""))[:500]
        if sess is None:
            sess = Session()
            SESSIONS[sess.id] = sess
            msgs = sess.greeting()
        else:
            msgs = sess.handle(text)
        self._send(200, json.dumps({"session": sess.id, "messages": msgs, "level": sess.last_level or ""}),
                   "application/json")


def main(port: int = 8000):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Symptom Navigator running at http://localhost:{port}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
