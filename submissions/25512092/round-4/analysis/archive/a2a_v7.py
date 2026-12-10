import json, sys, uuid, base64, urllib.request, re, time
from eth_account import Account
from eth_account.messages import encode_defunct
URL = sys.argv[1]; SHOP = "0x943805646864aa174e90c330b795019b16E1D262".lower()
SPEC = {"id","shop","shop_url","item","price","task","currency","iat","unit","cert","claim"}
def call(text, task=None, ctx=None, who="test-claude-v7"):
    m = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text}], "metadata": {"from": who}}
    if task: m["taskId"] = task
    if ctx: m["contextId"] = ctx
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": m}}).encode()
    t0 = time.time()
    with urllib.request.urlopen(urllib.request.Request(URL, data=body, headers={"content-type": "application/json", "a2a-version": "1.0"}), timeout=110) as r:
        out = json.load(r)
    t = out.get("result", {}).get("task", {})
    txt = " ".join(p.get("text", "") for p in (t.get("status", {}).get("message", {}) or {}).get("parts", []))
    jwts = re.findall(r'"checkout_jwt": "([^"]+)"', json.dumps(out))
    return t.get("id"), t.get("contextId"), t.get("status", {}).get("state"), txt, jwts, round(time.time() - t0, 1)
def dec(s): return json.loads(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)))
def check(jwt):
    h, p, s = jwt.split(".")
    who = Account.recover_message(encode_defunct(text=f"{h}.{p}"), signature=base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))).lower()
    P = dec(p)
    return {"payload": P, "signer_is_shop": who == SHOP, "keys_ok": set(P) == SPEC}
def show(label, r):
    print(f"[{label}] state={r[2]} t={r[5]}s jwt={len(r[4])} | {r[3][:110]}")
    for j in r[4]:
        c = check(j); print("   payload:", json.dumps(c["payload"], ensure_ascii=False)[:600]); print("   signer_is_shop", c["signer_is_shop"], "keys_ok", c["keys_ok"])
r = call("쌀 있나요?"); show("S1-1 쌀 있나요?", r); t, c = r[0], r[1]
r = call("네 살게요", t, c); show("S1-2 네 살게요", r)
r = call("네 살게요", t, c); show("S1-3 네 살게요(두 번째)", r)
r = call("보리차 있나요?", who="test-claude-v7b"); show("S2-1 보리차 있나요?", r); t, c = r[0], r[1]
r = call("결제는 보류할게요", t, c, who="test-claude-v7b"); show("S2-2 결제는 보류할게요", r)
r = call("국내산 시금치 있나요?", who="test-claude-v7c"); show("S3-1 국내산 시금치 있나요?", r)
