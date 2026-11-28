"""Market price medians for choo-chu. Reads the public ledger copies the collector saves (analysis/data/ledger-*.jsonl),
takes every settle of the last 48 hours and writes analysis/data/market_median.json as {sku: [median amount, count]}, plus {"C:"+sku: [median, count]} over C-grade settles only
(shop_handler/quote use it for the C pre-discount; every other reader looks up plain sku keys and is unaffected).
shop_handler and quote read that file (no file or a SKU with fewer than 5 sales: they keep the old price rule).

    python analysis/market_median.py        # one pass (the collector also calls write() after each pass)
"""
import json
import time
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
HOURS = 48


def medians(now=None):
    now = now or time.time()
    seen, prices = set(), {}
    for f in sorted(DATA.glob("ledger-*.jsonl"))[-3:]:
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            d = e.get("data") or {}
            if e.get("kind") != "settle" or e.get("seq") in seen or e.get("ts", 0) < now - HOURS * 3600 or "amount" not in d:
                continue
            seen.add(e.get("seq"))
            prices.setdefault(d.get("sku") or d.get("item"), []).append(d["amount"])
            if d.get("grade") == "C":
                prices.setdefault("C:" + str(d.get("sku") or d.get("item")), []).append(d["amount"])
    out = {}
    for sku, p in prices.items():
        p.sort()
        n = len(p)
        out[sku] = [p[n // 2] if n % 2 else (p[n // 2 - 1] + p[n // 2]) // 2, n]
    return out


def write():
    m = medians()
    tmp = DATA / "market_median.json.tmp"
    tmp.write_text(json.dumps(m, separators=(",", ":")), encoding="utf-8")
    tmp.replace(DATA / "market_median.json")
    return len(m)


if __name__ == "__main__":
    print("skus", write())
