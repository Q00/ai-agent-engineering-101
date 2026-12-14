#!/usr/bin/env python3
"""What actually moved through a shop's wallet on Maroo in the last hours? Standard library, public data only.

    python analysis/chain_flows.py [--hours 8] [shop names ...] > analysis/chain-$(date +%m%d-%H%M).md

A sealed sale hides its price on the market's ledger, but the transfer into the shop's wallet stays on chain. This
reads the last hours of blocks from the public RPC (batched eth_getBlockByNumber, about 1 block a second) and, for
each named shop, adds up:
  - customer payments: transfers in that carry 32 bytes of data (the SHA-256 of the checkout JWT)
  - any other transfer in (a top-up from outside the market would show here)
  - stock payments: transfers out to the market's wallet
  - any other transfer out (a refund to a customer would show here)
Without names it reports the eight shops at the top of the board.
"""
import argparse
import json
import time
import urllib.request

MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0", "content-type": "application/json"}   # the RPC answers 403 to urllib's default
SKEW = 395                                                                     # this server's clock is behind the market's


def get(path):
    with urllib.request.urlopen(urllib.request.Request(MARKET + path, headers=UA), timeout=90) as r:
        return json.load(r)


def rpc(body):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(RPC, data=json.dumps(body).encode(), headers=UA), timeout=60) as r:
                return json.load(r)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(1.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=8)
    ap.add_argument("shops", nargs="*")
    a = ap.parse_args()
    board = get("/api/board")
    wallets = {s["name"]: s["pubkey"].lower() for s in get("/api/shops")["shops"]}
    names = a.shops or [s["name"] for s in sorted((s for s in board["shops"] if s.get("rank")), key=lambda s: s["rank"])[:8]]
    names = [n for n in names if n in wallets]
    market = get("/api/chain")["market_address"].lower()
    watch = {wallets[n]: n for n in names}
    head = int(rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []})["result"], 16)
    start, rows = head - int(a.hours * 3600 / 1.03), []
    for lo in range(start, head + 1, 150):
        batch = [{"jsonrpc": "2.0", "id": i, "method": "eth_getBlockByNumber", "params": [hex(i), True]}
                 for i in range(lo, min(lo + 150, head + 1))]
        for r in rpc(batch):
            blk = r.get("result")
            for tx in (blk or {}).get("transactions", []):
                to, frm = (tx.get("to") or "").lower(), (tx.get("from") or "").lower()
                if to in watch or frm in watch:
                    rows.append((int(blk["timestamp"], 16), frm, to, int(tx["value"], 16) / 10 ** 15, len(tx.get("input", "0x")) // 2 - 1))
    p = print
    p(f"# Wallets on Maroo, the {a.hours:g} hours to {time.strftime('%Y-%m-%d %H:%M', time.localtime(time.time()))} KST\n")
    p("Credits (1,000 credits = 1 tOKRW). Net = customer payments + other in - stock payments - other out.\n")
    p("| shop | customer payments | credits | other in | stock payments | credits | other out | net | largest payments |")
    p("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for n in names:
        w = wallets[n]
        pay = [r for r in rows if r[2] == w and r[4] == 32]
        other_in = [r for r in rows if r[2] == w and r[4] != 32]
        stock = [r for r in rows if r[1] == w and r[2] == market]
        other_out = [r for r in rows if r[1] == w and r[2] != market]
        net = sum(r[3] for r in pay + other_in) - sum(r[3] for r in stock + other_out)
        big = ", ".join(f"{r[3]:,.0f}" for r in sorted(pay, key=lambda r: -r[3])[:4])
        p(f"| {n} | {len(pay)} | {sum(r[3] for r in pay):,.0f} | {sum(r[3] for r in other_in):,.0f} | {len(stock)} | "
          f"{sum(r[3] for r in stock):,.0f} | {sum(r[3] for r in other_out):,.0f} | {net:+,.0f} | {big} |")


if __name__ == "__main__":
    main()
