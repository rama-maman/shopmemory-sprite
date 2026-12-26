#!/usr/bin/env python3
"""ShopMemory Sprite — a personal shop-memory agent that lives on a Fly.io Sprite.

Memory persists on the Sprite disk (JSON ledger), so it survives sleep/wake.
The GitHub connector is reached only through the Sprites gateway: this process
never holds a GitHub token. Discovery uses `sprite-env connectors find github`
when available, otherwise the gateway list endpoint.
"""
import json, os, re, subprocess, urllib.request, urllib.error
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("SHOPMEMORY_DATA", ROOT / "data" / "ledger.json"))
PORT = int(os.environ.get("PORT", "8080"))
GATEWAY_LIST = os.environ.get("SPRITES_GATEWAY_LIST", "http://sprite.internal/v1/gateway/list")
GH_REPO = os.environ.get("SHOPMEMORY_GITHUB_REPO", "")  # e.g. owner/repo, set after repo exists

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def load():
    if DATA.exists():
        return json.loads(DATA.read_text())
    return {"debts": {}, "stock": {}, "cash": 0.0, "trail": [], "born": now()}

def save(state):
    DATA.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(DATA)

def remember(state, text):
    """Parse one plain-English memory. Returns (ok, reply). Every change keeps its source."""
    t = text.strip()
    low = t.lower()
    m = re.match(r"(.+?) owes? \$?([\d.,]+)", low)
    if m:
        name, amt = m.group(1).strip().title(), float(m.group(2).replace(",", ""))
        state["debts"][name] = round(state["debts"].get(name, 0) + amt, 2)
        reply = f"{name} now owes ${state['debts'][name]:.2f}."
    elif (m := re.match(r"(.+?) paid \$?([\d.,]+)", low)):
        name, amt = m.group(1).strip().title(), float(m.group(2).replace(",", ""))
        state["debts"][name] = round(state["debts"].get(name, 0) - amt, 2)
        state["cash"] = round(state["cash"] + amt, 2)
        if state["debts"][name] <= 0:
            del state["debts"][name]
            reply = f"{name} is clear. Cash ${state['cash']:.2f}."
        else:
            reply = f"{name} still owes ${state['debts'][name]:.2f}. Cash ${state['cash']:.2f}."
    elif (m := re.match(r"stock (.+?) (\d+)", low)):
        item, qty = m.group(1).strip(), int(m.group(2))
        state["stock"][item] = qty
        reply = f"Stock: {item} = {qty}."
    elif (m := re.match(r"sold (.+?) \$?([\d.,]+)", low)):
        item, amt = m.group(1).strip(), float(m.group(2).replace(",", ""))
        state["cash"] = round(state["cash"] + amt, 2)
        if item in state["stock"] and state["stock"][item] > 0:
            state["stock"][item] -= 1
        reply = f"Sold {item} for ${amt:.2f}. Cash ${state['cash']:.2f}."
    elif (m := re.match(r"correct (.+?) to \$?([\d.,]+)", low)):
        name, amt = m.group(1).strip().title(), float(m.group(2).replace(",", ""))
        state["debts"][name] = amt
        reply = f"Corrected: {name} owes ${amt:.2f}."
    elif (m := re.match(r"forget (.+)", low)):
        name = m.group(1).strip().title()
        state["debts"].pop(name, None)
        reply = f"Forgotten: {name}."
    else:
        return False, "Try: 'David owes $40', 'Sarah paid $10', 'stock rice 12', 'sold coffee $5', 'correct David to $35', 'forget David'."
    state["trail"].append({"at": now(), "said": t, "reply": reply})
    save(state)
    return True, reply

def summary(state):
    lines = [f"Cash: ${state['cash']:.2f}"]
    lines += [f"{n} owes ${a:.2f}" for n, a in sorted(state["debts"].items())] or ["No debts."]
    lines += [f"Stock {i}: {q}" for i, q in sorted(state["stock"].items())]
    return "\n".join(lines)

def find_github_connector():
    """Return (status, gateway_base_url_or_next_step). No token ever enters this process."""
    try:
        out = subprocess.run(["sprite-env", "connectors", "find", "github", "--json"],
                             capture_output=True, text=True, timeout=20)
        if out.returncode == 0 and out.stdout.strip():
            data = json.loads(out.stdout)
            conn = data.get("connector") or {}
            if data.get("match") == "connected" and conn.get("gateway_base_url"):
                return "connected", conn["gateway_base_url"].rstrip("/")
            return data.get("match", "unknown"), data.get("next_step", "")
    except Exception:
        pass
    try:
        with urllib.request.urlopen(GATEWAY_LIST, timeout=10) as r:
            data = json.loads(r.read())
        for c in data.get("connections", []):
            if "github" in json.dumps(c).lower() and c.get("gateway_base_url"):
                return "connected", c["gateway_base_url"].rstrip("/")
        return "not-connected", "Set up the GitHub connector in the Fly dashboard and attach this Sprite."
    except Exception as e:
        return "unreachable", f"Gateway list not reachable here ({type(e).__name__}); inside the Sprite it is {GATEWAY_LIST}."

def publish_ledger(state):
    """Post the daily ledger as a GitHub issue through the connector gateway (no auth header)."""
    status, base_or_step = find_github_connector()
    if status != "connected":
        return {"ok": False, "connector": status, "next_step": base_or_step}
    if not GH_REPO:
        return {"ok": False, "connector": "connected",
                "next_step": "Set SHOPMEMORY_GITHUB_REPO=owner/repo in the Sprite, then publish again."}
    body = json.dumps({"title": f"ShopMemory ledger {now()[:10]}",
                       "body": "```\n" + summary(state) + "\n```\nPosted by ShopMemory Sprite through the Sprites GitHub connector. No token lives in the Sprite."}).encode()
    req = urllib.request.Request(f"{base_or_step}/repos/{GH_REPO}/issues", data=body,
                                 headers={"Content-Type": "application/json", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            issue = json.loads(r.read())
        return {"ok": True, "connector": "connected", "issue": issue.get("html_url")}
    except urllib.error.HTTPError as e:
        return {"ok": False, "connector": "connected", "error": f"GitHub via gateway: HTTP {e.code}"}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ShopMemory Sprite</title><style>
*{box-sizing:border-box}body{margin:0;font-family:Georgia,serif;background:#0d0a08;color:#f5ead6}
.ink{position:fixed;inset:0;background:linear-gradient(115deg,#0d0a08 55%,#3a0d0d 55.2%,#120c08 78%);z-index:-1}
main{max-width:860px;margin:0 auto;padding:6vh 20px}
h1{font-size:clamp(44px,9vw,96px);line-height:.92;margin:0;text-transform:uppercase}
h1 em{color:#e8a33d;font-style:italic;text-transform:none}
.stamp{display:inline-block;border:3px solid #c0392b;color:#ff6b57;padding:4px 14px;transform:rotate(-4deg);font-family:monospace;letter-spacing:2px;margin:18px 0}
.card{background:#f5ead6;color:#17110b;padding:22px;box-shadow:12px 12px 0 #c0392b;transform:rotate(-.6deg)}
input{width:100%;font-size:20px;padding:14px;border:2px solid #17110b;background:#fff8ea;font-family:inherit}
button{margin-top:12px;background:#17110b;color:#f5ead6;border:0;padding:14px 22px;font-size:17px;cursor:pointer}
button:hover{background:#c0392b}pre{white-space:pre-wrap;font-size:18px;line-height:1.5}
small{opacity:.75}.trail{font-family:monospace;font-size:13px;opacity:.85}
</style></head><body><div class="ink"></div><main>
<h1>Shop<em>Memory</em><br>Sprite</h1><div class="stamp">LIVES ON FLY.IO · REMEMBERS AFTER SLEEP</div>
<div class="card"><p>Tell your shop agent one thing. It keeps the source of every number.</p>
<input id="t" placeholder="David owes $40" autofocus>
<button onclick="say()">Remember it</button> <button onclick="pub()">Publish ledger via GitHub connector</button>
<p id="r"></p><pre id="s">loading…</pre><div class="trail" id="trail"></div>
<small>Try: Sarah paid $10 · stock rice 12 · sold coffee $5 · correct David to $35 · forget David.
The GitHub token never enters this Sprite — the connector gateway holds it.</small></div>
<script>
async function load(){const d=await(await fetch('/api/state')).json();
document.getElementById('s').textContent=d.summary;
document.getElementById('trail').innerHTML=d.trail.slice(-6).map(x=>'↳ '+x.said+' → '+x.reply).join('<br>')}
async function say(){const t=document.getElementById('t');const d=await(await fetch('/api/remember',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t.value})})).json();
document.getElementById('r').textContent=d.reply;t.value='';load()}
async function pub(){const d=await(await fetch('/api/publish',{method:'POST'})).json();
document.getElementById('r').textContent=d.ok?('Published: '+d.issue):('Connector: '+d.connector+' — '+(d.next_step||d.error||''))}
document.getElementById('t').addEventListener('keydown',e=>{if(e.key==='Enter')say()});load();
</script></main></body></html>"""

class H(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path == "/":
            body = PAGE.encode()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        elif self.path == "/api/state":
            s = load(); self._json({"summary": summary(s), "state": s, "trail": s["trail"]})
        elif self.path == "/api/connector":
            status, detail = find_github_connector(); self._json({"connector": status, "detail": detail})
        elif self.path == "/health":
            self._json({"ok": True, "born": load().get("born")})
        else:
            self._json({"error": "not found"}, 404)
    def do_POST(self):
        state = load()
        if self.path == "/api/remember":
            n = int(self.headers.get("Content-Length", 0))
            text = json.loads(self.rfile.read(n) or b"{}").get("text", "")
            ok, reply = remember(state, text)
            self._json({"ok": ok, "reply": reply, "summary": summary(load())}, 200 if ok else 400)
        elif self.path == "/api/publish":
            self._json(publish_ledger(state))
        else:
            self._json({"error": "not found"}, 404)
    def log_message(self, *a):
        pass

if __name__ == "__main__":
    print(f"ShopMemory Sprite on :{PORT}, data {DATA}")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
