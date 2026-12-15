#!/usr/bin/env python3
"""Automatic refunds of customer payments that never became a sale (user 11-26 18:45 KST: "저런 금액은 그냥 자동으로 돌려줘";
12-01 owner "환불에 대해 자동으로 수행되도록 해줘": watch now sends due refunds itself, no approval step).

    .venv/bin/python ops/autorefund.py --scan [--hours 12]   scan the chain for unmatched payments into our shop wallet
    .venv/bin/python ops/autorefund.py --list                what is pending, refunded or held for the owner

A customer pays a checkout by a transfer to our shop wallet; the market then settles it. When the unit was gone or the
checkout broke, the money arrives and no sale follows ("paid, not settled"). This finds every transfer INTO our shop
wallet (scanning blocks over JSON-RPC, incrementally) that no settlement on the ledger names, and once it is 30 minutes
old with still no sale, has it sent back to the sender, the exact amount, once.

Not refunded: transfers from the market wallet (capital, grants), from any shop's wallet (information sold to shops),
from our own buyer wallet; anything over PER_TX_MAX or past DAY_MAX in a KST day (those wait for the owner: "held").
The transfer itself is the agent's refund tool (kit.pay); watch asks the agent with the exact recipient, amount and
paying transaction, and the refund tool records state/refunds.jsonl. State: state_dir/autorefund.json.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import httpx

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

ME = "0xab33840ee021b48202f8c24ac9b12d67422836f5"
GRACE = 30 * 60
PER_TX_MAX = 700_000            # 12-01 owner "환불에 대해 자동으로": covers one appliance checkout (fridge ~540k)
DAY_MAX = 1_500_000
RETRY = 2 * 3600                # an asked refund with no refunds.jsonl record after this is asked again
KST = 9 * 3600


def _state(cfg):
    return S.read_json(cfg["state_dir"] / "autorefund.json", {}) or {}


def _save(cfg, st):
    p = cfg["state_dir"] / "autorefund.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(p)


def scan(cfg, hours=None):
    """Add incoming transfers since the last scanned block (or `hours` back) to the state; classify each."""
    st = _state(cfg)
    rpc = (S.read_json(cfg["state_dir"] / "status_state.json", {}).get("chain") or {}).get("rpc")
    c = httpx.Client(timeout=30, headers={"content-type": "application/json", "user-agent": "r4-ops"})
    call = lambda m, p: c.post(rpc, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).json()["result"]
    latest = int(call("eth_blockNumber", []), 16)
    start = st.get("block")
    if hours or not start:
        tgt = time.time() - (hours or 1) * 3600
        lo, hi = latest - 400000, latest
        while lo < hi:
            mid = (lo + hi) // 2
            if int(call("eth_getBlockByNumber", [hex(mid), False])["timestamp"], 16) < tgt:
                lo = mid + 1
            else:
                hi = mid
        start = lo
    seen = st.setdefault("tx", {})
    for b0 in range(int(start), latest + 1, 40):
        batch = [{"jsonrpc": "2.0", "id": n, "method": "eth_getBlockByNumber", "params": [hex(n), True]}
                 for n in range(b0, min(latest + 1, b0 + 40))]
        for res in c.post(rpc, json=batch).json():
            bl = res.get("result") or {}
            for tx in bl.get("transactions") or []:
                if (tx.get("to") or "").lower() == ME and int(tx.get("value", "0x0"), 16) > 0 and tx["hash"] not in seen:
                    seen[tx["hash"]] = {"t": int(bl["timestamp"], 16), "from": tx["from"].lower(),
                                        "credits": int(tx["value"], 16) // 10 ** 15, "status": "new"}
    st["block"] = latest + 1
    classify(cfg, st)
    _save(cfg, st)
    return st


def classify(cfg, st, now=None):
    now = now or time.time()
    db = market_db.connect(cfg)
    try:
        settled = set()
        # 11-28 owner: our sales go sealed; a sealed row has no tx_hash until market_db fills it from the agent's record.
        # While any of OUR sealed rows is still unknown, an unmatched payment may be one of them: never refund it then.
        ours_ = {r["url"] for r in db.execute("select distinct url from shops where name=?", (cfg.get("name") or "yms979",))}
        sealed_unknown = 0
        for r in db.execute("select data from ledger where kind='settle' and round>=4"):
            d = json.loads(r["data"] or "null") or {}
            for k in ("tx_hash", "fee_tx_hash"):
                if d.get(k):
                    settled.add(d[k].lower())
            if "sealed" in d and not d.get("tx_hash") and S.norm_url(d.get("shop")) in ours_:
                sealed_unknown += 1
        skip = set()
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("pubkey"):
                skip.add(d["pubkey"].lower())
    finally:
        db.close()
    chain = S.read_json(cfg["state_dir"] / "status_state.json", {}).get("chain") or {}
    _, mk, _ = S.fetch(f"{cfg['market']}/api/chain", timeout=20)
    for d in (chain, mk if isinstance(mk, dict) else {}):
        for k, x in d.items():
            if ("addr" in k or k in ("market", "market_wallet")) and isinstance(x, str) and x.startswith("0x") and x.lower() != ME:
                skip.add(x.lower())                       # our buyer wallet, the market's wallet
    done = {str(r.get("ref_tx") or "").lower() for r in market_db.jsonl(cfg["dir"] / "state" / "refunds.jsonl")}
    day = time.strftime("%Y-%m-%d", time.gmtime(now + KST))
    spent = sum(v["credits"] for v in st.get("tx", {}).values()
                if v.get("status") in ("asked", "refunded") and time.strftime("%Y-%m-%d", time.gmtime(v.get("asked_at", 0) + KST)) == day)
    for h, v in st.get("tx", {}).items():
        if v["status"] in ("refunded", "sale", "not_customer"):
            continue
        if h.lower() in settled:
            v["status"] = "sale"
        elif h.lower() in done:
            v["status"] = "refunded"
        elif v["from"] in skip:
            v["status"] = "not_customer"
        elif now - v["t"] < GRACE:
            v["status"] = "waiting"
        elif v["status"] == "asked" and now - v.get("asked_at", 0) < RETRY:
            continue
        elif sealed_unknown:
            v["status"] = "sealed_wait"                   # re-checked every scan; becomes "sale" once the row is filled
        elif v["credits"] > PER_TX_MAX or spent + v["credits"] > DAY_MAX:
            v["status"] = "held"
        else:
            v["status"] = "due"
    return st


def due(cfg):
    return {h: v for h, v in _state(cfg).get("tx", {}).items() if v.get("status") == "due"}


def mark(cfg, h, status):
    st = _state(cfg)
    if h in st.get("tx", {}):
        st["tx"][h]["status"] = status
        st["tx"][h]["asked_at"] = int(time.time())
        _save(cfg, st)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--hours", type=float)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    if a.scan:
        scan(cfg, a.hours)
    st = _state(cfg)
    from collections import Counter
    print("scanned to block", st.get("block"), Counter(v["status"] for v in st.get("tx", {}).values()))
    if a.list or a.scan:
        for h, v in sorted(st.get("tx", {}).items(), key=lambda kv: kv[1]["t"]):
            if v["status"] not in ("sale",):
                print(time.strftime("%m-%d %H:%M KST", time.gmtime(v["t"] + KST)), h[:16], v["from"], v["credits"], v["status"])
