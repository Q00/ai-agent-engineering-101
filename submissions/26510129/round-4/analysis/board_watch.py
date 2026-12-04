#!/usr/bin/env python3
"""Record the board rank and wallet of the top shops every few minutes. Read-only.

    python analysis/board_watch.py <out.jsonl> [interval_s=300] [hours=6] [cached ledger.json]

One JSON line per reading: server time, board order (name -> rank) of the ranked shops, and the Maroo wallet of every
shop in WATCH. Made 12-05 02:40 after the board rank went 1 -> 6 (21:45 -> 02:20) while the wallet rose; the point
is to see what moves together with a change of place.
"""
import json, sys, time, urllib.request

MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}
OUT = sys.argv[1]
EVERY = int(sys.argv[2]) if len(sys.argv) > 2 else 300
END = time.time() + 3600 * (float(sys.argv[3]) if len(sys.argv) > 3 else 6)
WATCH = ["정직한 Daintlab마트", "SUNGJINHO", "아마-ZONE", "lee-sungsoo", "Kiro Select 가구·가전", "jiseokkk", "yms979",
         "ddolcom 만물상", "살림채움"]


def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + p, headers=UA), timeout=60))


def bal(addr):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return round(int(json.load(urllib.request.urlopen(req, timeout=20))["result"], 16) / 1e15)


pubkey, after = {}, 0
if len(sys.argv) > 4:                                 # optional cached ledger.json, so the first reading need not page from 0
    for e in json.load(open(sys.argv[4], encoding="utf-8")):
        d = e["data"]
        if e["kind"] == "join" and d.get("role") == "shop" and e.get("round") == 4:
            pubkey[d["name"]] = d["pubkey"]
        after = e["seq"]
while time.time() < END:
    try:
        while True:                                   # join rows only, to map names to wallets
            page = get(f"/api/ledger?after={after}")
            for e in page:
                d = e["data"]
                if e["kind"] == "join" and d.get("role") == "shop" and e.get("round") == 4:
                    pubkey[d["name"]] = d["pubkey"]
            if page:
                after = page[-1]["seq"]
            if len(page) < 500:
                break
        b = get("/api/board")
        ranks = {s["name"]: s["rank"] for s in b["shops"] if s.get("rank")}
        row = {"ts": round(time.time()), "rank": dict(sorted(ranks.items(), key=lambda kv: kv[1])[:15]),
               "wallet": {n: bal(pubkey[n]) for n in WATCH if n in pubkey}}
        with open(OUT, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception as ex:                           # keep recording through a network hiccup
        with open(OUT, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": round(time.time()), "error": repr(ex)[:200]}) + "\n")
    time.sleep(EVERY)
