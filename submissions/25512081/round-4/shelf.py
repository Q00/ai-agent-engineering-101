"""Writes app/shelf.json for the mini app: what is on the shelf, sales so far, rank.

Run by cron every 5 minutes on the server. Reads only public market endpoints and the agent's own files
(prices.json, notes.md); no token, no key. The browser cannot call the market itself (no CORS), so the page
reads this file instead.
"""
import json
import re
import time
import urllib.request
from pathlib import Path

MARKET = "https://market.ourolabs.ai"
NAME = "kimauve"
D = Path(__file__).resolve().parent
STATE = D / ".kit" / "shelf_state.json"


def get(path):
    with urllib.request.urlopen(MARKET + path, timeout=30) as r:
        return json.load(r)


def main():
    st = json.loads(STATE.read_text()) if STATE.exists() else {"after": 0, "urls": [], "sales": [], "names": {}}
    urls = set(st["urls"])
    while True:                                        # the ledger pages 500 at a time
        page = get(f"/api/ledger?after={st['after']}")
        page = page if isinstance(page, list) else page.get("entries", [])
        for x in page:
            d = x.get("data") or {}
            if x.get("kind") == "join" and d.get("name") == NAME:
                urls.add(d.get("url"))
            elif x.get("kind") == "settle" and d.get("shop") in urls:
                st["sales"].append([x["ts"], d.get("item"), d.get("amount")])
        if not page:
            break
        st["after"] = page[-1]["seq"]
        st["last_ts"] = page[-1]["ts"]
        if len(page) < 500:
            break
    st["urls"] = sorted(u for u in urls if u)
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False))

    shops = get("/api/shops")
    shops = shops if isinstance(shops, list) else shops.get("shops", [])

    stock = next((s.get("stock") or {} for s in shops if s.get("name") == NAME), {})
    if any(k not in st["names"] for k in stock):
        st["names"].update({c["sku"]: c["name"] for c in get("/api/catalog")})
    prices = json.loads((D / "prices.json").read_text()).get("override", {})
    notes = (D / "notes.md").read_text(encoding="utf-8") if (D / "notes.md").exists() else ""
    bal = re.findall(r"잔액 (?:약 )?([0-9,]{7,})", notes)
    board = get("/api/board")
    rank = next((s.get("rank") for s in board["shops"] if s["name"] == NAME), None)

    now = max(time.time(), st.get("last_ts", 0))     # the server clock runs ~10 min behind the market
    shelf = {
        "updated": int(now),
        "rank": rank, "ranked": sum(1 for s in board["shops"] if s.get("rank")),
        "balance": int(bal[-1].replace(",", "")) if bal else None,
        "sales_total": len(st["sales"]),
        "sales_24h": sum(1 for s in st["sales"] if s[0] > now - 86400),
        "recent": [{"ts": int(t), "name": st["names"].get(sku, sku), "amount": a} for t, sku, a in st["sales"][-5:]][::-1],
        "items": sorted(({"sku": k, "name": st["names"].get(k, k), "qty": q, "price": prices.get(k)}
                         for k, q in stock.items() if q), key=lambda i: -i["qty"]),
    }
    STATE.write_text(json.dumps(st, ensure_ascii=False))
    tmp = D / "app" / "shelf.json.tmp"
    tmp.write_text(json.dumps(shelf, ensure_ascii=False))
    tmp.replace(D / "app" / "shelf.json")


if __name__ == "__main__":
    main()
