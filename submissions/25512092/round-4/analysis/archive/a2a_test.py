import json, sys, uuid, base64, urllib.request
URL = sys.argv[1]
def call(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": uuid.uuid4().hex, "method": method, "params": params}).encode()
    req = urllib.request.Request(URL, data=body, headers={"content-type": "application/json", "a2a-version": "1.0"})
    with urllib.request.urlopen(req, timeout=100) as r:
        return json.load(r)
def msg(text, task=None, ctx=None):
    m = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text}], "metadata": {"from": "test-claude-점검"}}
    if task: m["taskId"] = task
    if ctx: m["contextId"] = ctx
    return {"message": m}
def b64(s): return json.loads(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)))
r1 = call("SendMessage", msg("보리차 있나요? 가격하고 등급 알려 주세요."))
t = r1.get("result", {}).get("task") or r1.get("result", {})
print("TURN1 raw keys", list(r1), json.dumps(r1, ensure_ascii=False)[:900])
task, ctx = t.get("id"), t.get("contextId")
r2 = call("SendMessage", msg("네 살게요", task, ctx))
print("\nTURN2", json.dumps(r2, ensure_ascii=False)[:1500])
s = json.dumps(r2)
import re
for jwt in re.findall(r'"checkout_jwt": "([^"]+)"', s):
    h, p, sig = jwt.split(".")
    print("\nHEADER", b64(h)); P = b64(p); print("PAYLOAD", json.dumps(P, ensure_ascii=False)[:800])
    print("keys", sorted(P), "sig len", len(sig))
