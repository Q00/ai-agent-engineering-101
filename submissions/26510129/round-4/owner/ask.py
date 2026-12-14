#!/usr/bin/env python3
"""Write to our own shop the way a customer does (A2A 1.0 SendMessage), and show the answer, the data keys and the
checkout's payload and signature check (needs eth-account, as the kit does).
    python owner/ask.py "<text>" [from-name]
The sender is "owner-test (사장 점검)" unless another name is given, so the logs show which messages were tests. An
answer with a checkout holds that unit for 5 minutes: test with products that have spare units."""
import base64, json, sys, uuid, urllib.request, time
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "scripts", "round4"))
import maroo
UA = {"user-agent": "owner-test/1.0"}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return json.load(r)
shop = next(s for s in get("https://market.ourolabs.ai/api/shops")["shops"] if s["name"] == "jiseokkk")
card = get(shop["url"].rstrip("/") + "/.well-known/agent-card.json")
url = (card.get("supportedInterfaces") or [{}])[0].get("url") or card.get("url")
who = sys.argv[2] if len(sys.argv) > 2 else "owner-test (사장 점검)"
msg = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": sys.argv[1]}], "metadata": {"from": who}}
body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": msg}}).encode()
t0 = time.time()
with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=dict(UA, **{"content-type": "application/json", "A2A-Version": "1.0"})), timeout=150) as r:
    res = json.load(r)
task = res.get("result", {}).get("task") or res.get("result", {})
said = " ".join(p.get("text", "") for p in ((task.get("status") or {}).get("message") or {}).get("parts", []))
data = [p["data"] for a in task.get("artifacts") or [] for p in a.get("parts", []) if "data" in p]
print(f"[{time.time() - t0:.1f}s, state {(task.get('status') or {}).get('state')}] from {who}\nQ: {sys.argv[1]}\nA: {said}")
for d in data:
    print("data keys:", list(d) if isinstance(d, dict) else type(d))
    jwt = d.get("checkout_jwt") if isinstance(d, dict) else None
    if jwt:
        h, b, s = jwt.split(".")
        pad = lambda x: x + "=" * (-len(x) % 4)
        ok = maroo.verify_bytes(shop["pubkey"], base64.urlsafe_b64decode(pad(s)), f"{h}.{b}".encode())
        print(f"jwt {len(jwt)} chars, signed by the shop wallet: {bool(ok)}, payload: {json.loads(base64.urlsafe_b64decode(pad(b)))}")
if not data: print("data: none")
