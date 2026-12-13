#!/usr/bin/env python3
"""replay2 (12/14): replay.py with the parse lane stubbed (ask_model), the owner_code bodies copied, today's stock.

Replay real customer messages through two versions of the response tool and compare their decisions.

    python replay.py BASE CAND [--out diff.json] [--limit N]

BASE and CAND are logic.py files (the live chain or a single file). Each runs in its own temporary root with copies of
the agent's talk_rules.json and policy.json, the archived response layers (for the live chain), an empty lock file and
an empty talk memory. The network is replaced: inventory is a fixed snapshot of our stock, the catalog and shop list
are read once from the market, the parse model returns nothing (word rules decide, the same for both), and checkout
signatures are fake and always verify. Nothing is written to the agent's own folder and no money moves.

Messages come from the agent's logs/talk.jsonl. A conversation is one customer's messages with gaps under 5 minutes;
locks and memory start empty for each conversation. For every message the decision is (state, checkout sku and
price or none, reply text) and the two versions are compared.
"""
import argparse, asyncio, base64, json, os, shutil, sys, time, urllib.request
from pathlib import Path

AG = "/home/agent/round4/submissions/26510118/round-4"
ADDR = "0x2df8766BaC5cB2f82e7AA90553902C67a7e2080B"
SHOP_URL = "https://replay.invalid"
NAME = "Kiro Select 가구·가전"


def get(path):
    req = urllib.request.Request("https://market.ourolabs.ai/api/" + path, headers={"user-agent": "kiro-replay"})
    return json.load(urllib.request.urlopen(req, timeout=60))


CATALOG = get("catalog")
CAT = {c["sku"]: c for c in CATALOG}
# our stock as it was during the evening (main four, trials, the two sold-out trial items) with fresh A units
STOCK = {i["sku"]: i["target"] for i in json.load(open(AG + "/data/tables/stock.json", encoding="utf-8"))["items"]}  # replay2: today's table


START = time.time()


def inventory(now):
    now = START                                        # one fixed clock, so both versions quote the same window
    units = []
    for sku, n in STOCK.items():
        c = CAT[sku]
        price = c.get("price") or c.get("list_price")
        for i in range(n):
            units.append({"unit": f"u-{sku[1:7]}{i}", "sku": sku, "name": c["name"], "kind": "goods",
                          "category": c.get("category", ""), "list_price": price, "cost": int(price * 0.65),
                          "supplied_at": int(now) - 3600, "grade": "A", "expires_at": None})
    return {"units": units, "restock": {"open": False, "opens_at": int(now) + 600, "closes_at": int(now) + 780}}


class Kit:
    shop_url, name, testing, market = SHOP_URL, NAME, False, "https://market.ourolabs.ai"

    def address(self, role):
        return ADDR

    def token(self, role):
        return "replay-token"

    def sign_jwt(self, payload, role):
        b = base64.urlsafe_b64encode(json.dumps(payload, ensure_ascii=False).encode()).decode().rstrip("=")
        return "h." + b + ".s"

    def canon(self, obj):
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def payload(jwt):
    b = jwt.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))


def fake_read(c, p, **kw):
    if p == "inventory":
        return inventory(time.time())
    if p == "catalog":
        return CATALOG
    if p == "shops":
        return {"shops": [{"name": NAME, "url": SHOP_URL, "pubkey": ADDR}]}
    raise ValueError("replay: no network for " + p)


async def fake_model(s, m, r):
    return None


async def fake_ask(body):
    return None


def load(logic, root):
    root = Path(root)
    shutil.rmtree(root, ignore_errors=True)
    (root / "data").mkdir(parents=True)
    extra = ("customers.jsonl",) if os.environ.get("REPLAY_CUSTOMERS") else ()
    for f in ("talk_rules.json", "policy.json", "response_v10_logic.py", "response_v12_logic.py",
              "response_v13_logic.py", *extra):
        if Path(AG, "data", f).exists():
            shutil.copy(Path(AG, "data", f), root / "data" / f)
    for lib in os.environ.get("REPLAY_TOOLS", "").split(","):
        if lib:
            (root / "tools" / Path(lib).name).mkdir(parents=True, exist_ok=True)
            shutil.copy(Path(lib) / "logic.py", root / "tools" / Path(lib).name / "logic.py")
    oc = Path(AG, "data", "owner_code")                # replay2: the hash-pinned bodies, so stubs load as live
    (root / "data" / "owner_code").mkdir(exist_ok=True)
    (root / "data" / "tables").mkdir(exist_ok=True)
    shutil.copy(Path(AG, "data", "tables", "stock.json"), root / "data" / "tables" / "stock.json")
    for f in oc.glob("*.body*.py"):
        shutil.copy(f, root / "data" / "owner_code" / f.name)
    os.chdir(root)
    ns = {"__name__": "logic", "__file__": str(logic)}
    exec(compile(Path(logic).read_text(encoding="utf-8"), str(logic), "exec"), ns)
    ns.update(read=fake_read, verify=lambda c, k, j, p: True, model=fake_model, shop_intake=lambda a: None,
              ask_model=fake_ask)              # replay2: the parse lane is never called (its daily cap is the shop's)
    return ns, root


def reset(root):
    (root / "data" / "checkout_locks.json").write_text("{}")
    (root / "data" / "talk_memory.json").write_text("{}")


def conversations(limit=None):
    msgs = [json.loads(x) for x in open(f"{AG}/logs/talk.jsonl", encoding="utf-8", errors="replace") if x.strip()]
    msgs = [m for m in msgs if m.get("text") and m.get("from")]
    if limit:
        msgs = msgs[-limit:]
    convs, last = [], {}
    for m in msgs:
        key = m["from"]
        if key in last and m["ts"] - last[key][0] < 300:
            last[key][1].append(m)
        else:
            c = [m]
            convs.append(c)
            last[key] = [m["ts"], c]
        last[key][0] = m["ts"]
    return convs


def decide(ns, root, convs):
    out = []
    kit = Kit()
    for n, conv in enumerate(convs):
        reset(root)
        os.chdir(root)
        for m in conv:
            a = {"text": m["text"], "claimed_from": m["from"], "context_id": f"conv-{n}"}
            try:
                y = ns["run"](a, kit)
            except Exception as e:
                y = {"reply": f"EXC {type(e).__name__}: {e}", "state": "error"}
            j = (y.get("data") or {}).get("checkout_jwt") if isinstance(y, dict) else None
            co = None
            if j:
                p = payload(j)
                co = [p["item"], p["price"]]
            out.append({"ts": m["ts"], "from": m["from"], "text": m["text"][:160], "state": y.get("state"),
                        "checkout": co, "reply": str(y.get("reply"))[:220], "defer": bool(y.get("defer"))})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("cand")
    ap.add_argument("--out", default="/tmp/replay-diff.json")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    convs = conversations(a.limit)
    base_ns, base_root = load(Path(a.base).resolve(), "/tmp/rp/base")
    b = decide(base_ns, base_root, convs)
    cand_ns, cand_root = load(Path(a.cand).resolve(), "/tmp/rp/cand")
    c = decide(cand_ns, cand_root, convs)
    diff = []
    for x, y in zip(b, c):
        kx, ky = (x["state"], x["checkout"], x["defer"]), (y["state"], y["checkout"], y["defer"])
        if kx != ky or x["reply"] != y["reply"]:
            diff.append({"ts": time.strftime("%m-%d %H:%M", time.localtime(x["ts"])), "from": x["from"],
                         "text": x["text"], "base": [x["state"], x["checkout"], x["defer"], x["reply"]],
                         "cand": [y["state"], y["checkout"], y["defer"], y["reply"]],
                         "decision_changed": kx != ky})
    json.dump(diff, open(a.out, "w"), ensure_ascii=False, indent=1)
    co_b = sum(1 for x in b if x["checkout"])
    co_c = sum(1 for x in c if x["checkout"])
    exc_b = sum(1 for x in b if x["state"] == "error")
    exc_c = sum(1 for x in c if x["state"] == "error")
    print(json.dumps({"messages": len(b), "conversations": len(convs), "checkouts": [co_b, co_c],
                      "errors": [exc_b, exc_c], "differences": len(diff),
                      "decision_changes": sum(1 for d in diff if d["decision_changed"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
