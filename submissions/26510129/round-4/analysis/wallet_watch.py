#!/usr/bin/env python3
"""Record chosen shops' wallets from Maroo every <interval> seconds. Read-only, standard library.

    python analysis/wallet_watch.py <out.jsonl> <interval s> <hours> <shop name> [<shop name> ...]

One line per reading: {"ts": server time, "wallet": {name: credits}}. Addresses come from /api/shops (pubkey).
A failed reading is skipped, not fatal. Made 12-06 17:40 when the user set the goal "our wallet above yeonsong2's";
the board recorder (board_watch.py) only keeps wallets of the board's top shops, and yeonsong2 sits at board 16-25.
"""
import json, sys, time, urllib.request

OUT, EVERY, HOURS, NAMES = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4:]
UA = {"user-agent": "market-study/1.0"}


def get(url, data=None):
    h = dict(UA, **({"content-type": "application/json"} if data else {}))
    return json.load(urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=30))


def addresses():
    return {s["name"]: s["pubkey"] for s in get("https://market.ourolabs.ai/api/shops")["shops"] if s["name"] in NAMES}


addr, end = addresses(), time.time() + HOURS * 3600
while time.time() < end:
    try:
        w = {}
        for n, a in addr.items():
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [a, "latest"]}).encode()
            w[n] = round(int(get("https://rpc-testnet.maroo.io", body)["result"], 16) / 1e15)
        with open(OUT, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(time.time()), "wallet": w}, ensure_ascii=False) + "\n")
        if len(addr) < len(NAMES):
            addr = addresses()
    except Exception as e:
        print(time.strftime("%m-%d %H:%M"), "reading failed:", type(e).__name__, e, file=sys.stderr, flush=True)
    time.sleep(EVERY)
