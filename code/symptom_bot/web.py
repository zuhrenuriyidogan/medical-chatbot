"""Minimal local web UI (standard library only):  python -m symptom_bot --web  ->  http://localhost:8000
Sessions live in memory only and are never written to disk."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .dialogue import Session

SESSIONS: dict = {}

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Symptom Navigator</title>
<style>
:root{--brand:#0b5c8a;--brand2:#0f7bb8;--ink:#1b2733;--muted:#5b6b7a;--line:#dbe3ea;--bg:#eef3f7;
 --em:#c0392b;--emb:#fdecec;--ur:#d35400;--urb:#fff1e3;--so:#b7950b;--sob:#fff9db;--ro:#1e8449;--rob:#e8f6ec}
*{box-sizing:border-box}
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:var(--bg);margin:0;color:var(--ink)}
.wrap{max-width:760px;margin:0 auto;height:100vh;height:100dvh;display:flex;flex-direction:column;background:#f8fafc;
 box-shadow:0 0 0 1px var(--line),0 10px 40px rgba(16,42,67,.08)}
header{padding:14px 18px;background:linear-gradient(135deg,var(--brand),var(--brand2));color:#fff;display:flex;
 align-items:center;gap:12px}
.logo{width:38px;height:38px;border-radius:10px;background:rgba(255,255,255,.18);display:grid;place-items:center;
 font-size:22px;font-weight:700;flex:none}
.ttl{flex:1;min-width:0}.ttl h1{margin:0;font-size:17px;letter-spacing:.2px}
.ttl p{margin:2px 0 0;font-size:12px;opacity:.88}
.hbtn{background:rgba(255,255,255,.16);color:#fff;border:1px solid rgba(255,255,255,.35);border-radius:8px;
 padding:7px 11px;font-size:13px;cursor:pointer;white-space:nowrap}
.hbtn:hover{background:rgba(255,255,255,.28)}
.sos{background:#fff;color:var(--em);border:0;font-weight:700;text-decoration:none}
.sos:hover{background:#ffecec}
.steps{display:flex;gap:4px;padding:10px 14px;background:#fff;border-bottom:1px solid var(--line);overflow-x:auto}
.step{flex:1;min-width:64px;text-align:center;font-size:11px;color:var(--muted);padding-top:7px;position:relative;
 white-space:nowrap}
.step:before{content:"";position:absolute;top:0;left:2px;right:2px;height:4px;border-radius:4px;background:var(--line)}
.step.done:before{background:#8fc1de}.step.on:before{background:var(--brand)}.step.on{color:var(--brand);font-weight:600}
#log{flex:1;overflow-y:auto;padding:18px 14px 8px}
.row{display:flex;gap:8px;margin:6px 0;align-items:flex-end}.row.me{justify-content:flex-end}
.av{width:28px;height:28px;border-radius:50%;background:var(--brand);color:#fff;display:grid;place-items:center;
 font-size:13px;flex:none}
.row.cont .av{visibility:hidden}
.m{max-width:82%;padding:10px 13px;border-radius:14px;white-space:pre-wrap;line-height:1.45;font-size:14.5px;
 animation:pop .18s ease-out}
.bot .m{background:#fff;border:1px solid var(--line);border-bottom-left-radius:4px}
.me .m{background:var(--brand);color:#fff;border-bottom-right-radius:4px}
@keyframes pop{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.card{max-width:88%;border-radius:14px;padding:14px 16px;border:2px solid;animation:pop .2s ease-out}
.card .lvl{display:flex;align-items:center;gap:8px;font-weight:700;font-size:16px;margin-bottom:6px}
.card .ic{width:26px;height:26px;border-radius:50%;display:grid;place-items:center;color:#fff;font-size:14px}
.card .adv{white-space:pre-wrap;line-height:1.45;font-size:14.5px}
.card .extra{margin-top:8px;padding-top:8px;border-top:1px dashed currentColor;font-size:13.5px;line-height:1.45;
 white-space:pre-wrap;color:var(--ink);opacity:.92}
.EMERGENCY{background:var(--emb);border-color:var(--em)}.EMERGENCY .lvl{color:var(--em)}.EMERGENCY .ic{background:var(--em)}
.URGENT{background:var(--urb);border-color:var(--ur)}.URGENT .lvl{color:var(--ur)}.URGENT .ic{background:var(--ur)}
.SOON{background:var(--sob);border-color:var(--so)}.SOON .lvl{color:#8a6d00}.SOON .ic{background:var(--so)}
.ROUTINE{background:var(--rob);border-color:var(--ro)}.ROUTINE .lvl{color:var(--ro)}.ROUTINE .ic{background:var(--ro)}
.EMERGENCY.card{animation:pop .2s ease-out,pulse 1.6s ease-in-out 2}
@keyframes pulse{50%{box-shadow:0 0 0 6px rgba(192,57,43,.18)}}
.call{display:inline-block;margin-top:10px;background:var(--em);color:#fff;font-weight:700;padding:8px 14px;
 border-radius:8px;text-decoration:none}
.doc{background:#fff;border:1px solid var(--line);border-left:4px solid var(--brand);border-radius:10px;padding:12px 14px;
 font-size:13.5px;line-height:1.5;white-space:pre-wrap;max-width:88%}
.doc .tools{margin-top:8px;display:flex;gap:6px}
.doc button{font-size:12.5px;padding:5px 10px;border-radius:6px;border:1px solid var(--line);background:#f3f7fa;cursor:pointer}
.typing{display:inline-flex;gap:4px;padding:12px 14px;background:#fff;border:1px solid var(--line);border-radius:14px}
.typing i{width:6px;height:6px;border-radius:50%;background:#9fb0bf;animation:blink 1s infinite}
.typing i:nth-child(2){animation-delay:.15s}.typing i:nth-child(3){animation-delay:.3s}
@keyframes blink{0%,80%,100%{opacity:.3}40%{opacity:1}}
#chips{display:flex;flex-wrap:wrap;gap:6px;padding:8px 14px 0;background:#fff;border-top:1px solid var(--line)}
#chips:empty{display:none}
.chip{border:1px solid #b8cbdb;background:#fff;color:var(--brand);border-radius:999px;padding:6px 12px;font-size:13.5px;
 cursor:pointer;transition:.12s}
.chip:hover{background:#eaf3fa}.chip.sel{background:var(--brand);color:#fff;border-color:var(--brand)}
.chip.go{background:var(--brand);color:#fff;border-color:var(--brand);font-weight:600}
.chip.sev{min-width:36px;text-align:center;padding:6px 0}
.chip.warn{border-color:#e2a59f;color:var(--em)}.chip.warn.sel{background:var(--em);color:#fff}
form{display:flex;gap:8px;padding:10px 14px 14px;background:#fff}
input{flex:1;padding:11px 13px;border:1px solid #b9c4cf;border-radius:10px;font-size:15px;outline:none}
input:focus{border-color:var(--brand);box-shadow:0 0 0 3px rgba(11,92,138,.15)}
.send{padding:0 18px;border:0;border-radius:10px;background:var(--brand);color:#fff;font-size:15px;cursor:pointer}
.send:disabled{opacity:.5;cursor:default}
.foot{font-size:11px;color:var(--muted);text-align:center;padding:0 14px 10px;background:#fff}
@media (max-width:520px){.ttl p{display:none}.m,.card,.doc{max-width:92%}.hbtn span{display:none}}
@media print{header,.steps,#chips,form,.foot,.row:not(.print){display:none!important}.wrap{box-shadow:none;height:auto}
 #log{overflow:visible}.doc{max-width:100%;border:0}}
</style></head><body><div class="wrap">
<header><div class="logo">+</div>
<div class="ttl"><h1>Symptom Navigator</h1><p>Initial screening &amp; care navigation &middot; not a diagnosis</p></div>
<a class="hbtn sos" href="tel:112" title="Emergency">&#9742; 112</a>
<button class="hbtn" id="rs" title="Start over">&#8635; <span>Restart</span></button></header>
<div class="steps" id="steps"></div>
<div id="log" aria-live="polite"></div>
<div id="chips"></div>
<form id="f"><input id="t" autocomplete="off" placeholder="Describe your symptoms..." autofocus>
<button class="send" id="sb">Send</button></form>
<div class="foot">Runs locally &middot; nothing you type is stored or sent anywhere &middot; illustrative, not clinically validated</div>
</div>
<script>
let sid=null,state='complaint',busy=false,lastBot='',pendingCard=null;
const log=document.getElementById('log'),chips=document.getElementById('chips'),inp=document.getElementById('t');
const STEPS=[['complaint','Complaint'],['age','Age'],['safety','Red flags'],['duration','Duration'],
 ['severity','Severity'],['followup','Questions'],['done_offer','Result']];
const ICON={EMERGENCY:'!',URGENT:'&#9650;',SOON:'&#9679;',ROUTINE:'&#10003;'};
const SAFETY=['Severe trouble breathing','Chest pain / pressure','Stroke signs (face, arm, speech)',
 'Fainting','New confusion','Heavy bleeding'];
function el(tag,cls,html){const d=document.createElement(tag);if(cls)d.className=cls;if(html!=null)d.innerHTML=html;return d}
// Keep the newest message in view.  Scroll after the browser has laid out the page, and again whenever
// the chat area changes size (the answer buttons below it are redrawn after each reply and shrink it).
function scroll(){requestAnimationFrame(()=>{log.scrollTop=log.scrollHeight})}
new ResizeObserver(scroll).observe(log);
function drawSteps(){const st=state==='clarify_number'?'complaint':state;const i=STEPS.findIndex(s=>s[0]===st);const box=document.getElementById('steps');box.innerHTML='';
 STEPS.forEach((s,k)=>{box.appendChild(el('div','step'+(k<i?' done':k===i?' on':''),s[1]))})}
function row(who,node){const prev=log.lastElementChild;const r=el('div','row '+who);
 if(who==='bot'&&prev&&prev.classList.contains('bot'))r.classList.add('cont');
 if(who==='bot')r.appendChild(el('div','av','+'));r.appendChild(node);log.appendChild(r);scroll();return r}
function addText(t,who){const m=el('div','m');m.textContent=t;row(who,m)}
function addResult(title,level){const c=el('div','card '+level);
 c.innerHTML='<div class="lvl"><span class="ic">'+(ICON[level]||'')+'</span><span></span></div><div class="adv"></div>';
 c.querySelector('.lvl span:last-child').textContent=title;row('bot',c);pendingCard=c;return c}
function addDoc(t){const d=el('div','doc');d.textContent=t;const tl=el('div','tools');
 const cp=el('button',null,'Copy');cp.onclick=()=>{navigator.clipboard&&navigator.clipboard.writeText(t);cp.textContent='Copied'};
 const pr=el('button',null,'Print');pr.onclick=()=>{document.querySelectorAll('.row').forEach(x=>x.classList.remove('print'));
  d.parentNode.classList.add('print');window.print()};
 tl.append(cp,pr);d.appendChild(tl);row('bot',d)}
function render(msgs,level){pendingCard=null;
 msgs.forEach(t=>{
  if(t.startsWith('RESULT: ')){addResult(t.slice(8),level);return}
  if(t.startsWith('SUMMARY FOR YOUR DOCTOR')){addDoc(t);return}
  if(pendingCard&&!t.startsWith('Would you like')){const a=pendingCard.querySelector('.adv');
   if(!a.textContent){a.textContent=t;if(level==='EMERGENCY'){const k=el('a','call','&#9742; Call 112 now');k.href='tel:112';
    pendingCard.appendChild(k)}}
   else{const x=el('div','extra');x.textContent=t;pendingCard.insertBefore(x,pendingCard.querySelector('.call'))}
   scroll();return}
  pendingCard=null;addText(t,'bot');lastBot=t});}
function chip(label,val,cls){const b=el('button','chip'+(cls?' '+cls:''));b.type='button';b.textContent=label;
 b.onclick=()=>say(val==null?label:val);chips.appendChild(b);return b}
function drawChips(){chips.innerHTML='';
 if(busy)return;
 if(state==='complaint'){['Sore throat and cough','Headache and nausea','Burning when I pee','Chest pain',
  'Stomach pain','Itchy rash'].forEach(x=>chip(x));inp.placeholder='Describe your symptoms...';return}
 if(state==='age'){['8 months','5','25','45','70'].forEach(x=>chip(x));inp.placeholder='Age, e.g. 34';return}
 if(state==='safety'){const sel=new Set();SAFETY.forEach((s,i)=>{const b=chip((i+1)+'. '+s,null,'warn');
   b.onclick=()=>{sel.has(i+1)?sel.delete(i+1):sel.add(i+1);b.classList.toggle('sel')}});
  chip('None of these','none','go');const c=chip('Confirm selected',null,'go');
  c.onclick=()=>say(sel.size?[...sel].join(' and '):'none');inp.placeholder="Numbers (e.g. '2 and 3') or 'none'";return}
 if(state==='duration'){['Since this morning','Yesterday','3 days','1 week','3 weeks'].forEach(x=>chip(x));
  inp.placeholder='e.g. 2 days';return}
 if(state==='severity'){for(let i=1;i<=10;i++)chip(String(i),null,'sev');inp.placeholder='1 - 10';return}
 if(state==='clarify_number'){chip('Yes','yes','go');chip('No','no');inp.placeholder="yes / no, or e.g. '10 hours'";return}
 if(state==='followup'&&/\(yes \/ no\)$/.test(lastBot)){chip('Yes','yes','go');chip('No','no');inp.placeholder='yes / no';return}
 if(state==='done_offer'){chip('Summary for my doctor','yes','go');chip('Why this result?','why');chip('Start over','restart');
  inp.placeholder="Type 'why', 'yes' or 'restart'";return}
 inp.placeholder='Type here...'}
async function send(text){busy=true;drawChips();document.getElementById('sb').disabled=true;
 const ty=el('div','typing','<i></i><i></i><i></i>');const tr=row('bot',ty);
 try{const r=await fetch('/api/message',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({session:sid,text})});const j=await r.json();
  await new Promise(z=>setTimeout(z,250));tr.remove();sid=j.session;state=j.state||state;render(j.messages,j.level)}
 catch(e){tr.remove();addText('Connection problem - is the server still running?','bot')}
 busy=false;document.getElementById('sb').disabled=false;drawSteps();drawChips();scroll();inp.focus()}
function say(v){if(busy)return;v=String(v).trim();if(!v)return;addText(v,'me');inp.value='';send(v)}
document.getElementById('f').onsubmit=e=>{e.preventDefault();say(inp.value)};
document.getElementById('rs').onclick=()=>{if(busy)return;log.innerHTML='';sid=null;state='complaint';send('')};
drawSteps();send('');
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
        self._send(200, json.dumps({"session": sess.id, "messages": msgs, "level": sess.last_level or "",
                               "state": sess.state}),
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
