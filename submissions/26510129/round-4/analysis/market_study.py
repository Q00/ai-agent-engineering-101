#!/usr/bin/env python3
"""Round 4 market study: why do most shops lose money, and what does the village ask for that nobody stocks?

    python market_study.py                 # prints a report (markdown) to stdout
    python market_study.py > market-$(date +%m%d-%H%M).md

Reads only public data: the ledger, /api/board, /api/shops, /api/village, /api/catalog, the customers' forum
posts, and each shop wallet's balance on Maroo testnet. Standard library only.
"""
import collections
import json
import statistics as st
import time
import urllib.request

MARKET = "https://market.ourolabs.ai"
RPC = "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}     # the Maroo RPC answers 403 (error 1010) to Python's default User-Agent
CREDIT_WEI = 10 ** 15                       # 1,000 credits = 1 tOKRW (GET /api/chain)
# need: (words a household uses when it thinks, words in catalog names that serve it)
NEEDS = {
    "계란": (["계란", "달걀"], ["계란", "란 "]),
    "두부": (["두부"], ["두부"]),
    "채소": (["채소", "야채", "상추", "잎채소"], ["시금치", "상추", "쌈채소", "부추", "샐러드", "배추", "양배추"]),
    "생선": (["생선", "고등어", "가자미"], ["고등어", "가자미", "갈치", "조기", "연어", "명태", "삼치", "꽁치"]),
    "우유": (["우유"], ["우유"]),
    "두유": (["두유"], ["두유"]),
    "요거트": (["요거트", "요구르트"], ["요거트", "요구르트"]),
    "나물·반찬": (["나물", "반찬"], ["나물", "반찬"]),
    "차": (["차와", "차랑", "차도", "차는", "차가", "보리차", "티백"], ["티백", "보리차", "둥굴레차", "녹차", "허브차"]),
    "커피": (["커피"], ["커피"]),
    "빵": (["빵", "도넛", "카스텔라"], ["빵", "도넛", "카스텔라"]),
    "고기": (["고기", "돼지", "삼겹", "갈비", "치킨"], ["돼지", "삼겹", "목살", "한우", "소고기", "닭가슴살", "갈비"]),
    "김치": (["김치"], ["김치"]),
    "쌀·잡곡": (["쌀", "보리", "콩"], ["쌀", "현미", "보리", "잡곡"]),
    "과일": (["과일", "사과"], ["사과", "배 ", "귤", "감귤", "바나나", "딸기", "과일"]),
    "과자·간식": (["과자", "간식", "견과"], ["과자", "스틱", "칩", "견과", "땅콩"]),
    "즉석·면": (["즉석", "간편식", "라면", "국수", "파스타"], ["즉석", "라면", "국수", "칼국수", "스파게티", "파스타", "햇반", "오뚜기밥"]),
    "세탁용품": (["세탁"], ["세탁", "세제", "섬유유연"]),
    "구강용품": (["치약", "칫솔", "구강"], ["치약", "칫솔"]),
    "티슈": (["티슈", "휴지"], ["티슈", "휴지", "화장지", "롤"]),
}


def get(path):
    req = urllib.request.Request(MARKET + path, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def balance(address):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [address, "latest"]}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    with urllib.request.urlopen(req, timeout=20) as r:
        return int(json.load(r)["result"], 16) / CREDIT_WEI


def ledger():
    out, after = [], 0
    while True:
        page = get(f"/api/ledger?after={after}")
        out += page
        if len(page) < 500:
            return [e for e in out if e.get("round") == 4]
        after = page[-1]["seq"]


def main():
    L = ledger()
    board = get("/api/board")
    shops_live = get("/api/shops")["shops"]
    village = get("/api/village")
    catalog = {c["sku"]: c for c in get("/api/catalog")}
    forum = get("/api/forum?role=buyer")
    t0 = next(e["ts"] for e in L if e["kind"] == "grant")      # the round's first shop grant; the 'round' entry is older
    t1 = L[-1]["ts"]
    hours = (t1 - t0) / 3600

    url2name, pubkey = {}, {}
    for e in L:
        d = e["data"]
        if e["kind"] == "join" and d.get("role") == "shop":
            pubkey[d["name"]] = d["pubkey"]
            if d.get("url"):
                url2name[d["url"].rstrip("/")] = d["name"]

    def shop_of(d):
        return url2name.get((d.get("shop") or "").rstrip("/"), d.get("shop"))

    deals, revenue, spent, expired, units = (collections.Counter() for _ in range(5))
    sold_sku, cost_sku = collections.Counter(), collections.defaultdict(list)
    price_sku = collections.defaultdict(list)
    for e in L:
        d = e["data"]
        if e["kind"] == "settle":
            n = shop_of(d)
            deals[n] += 1
            revenue[n] += d.get("amount") or 0
            if d.get("sku"):
                sold_sku[d["sku"]] += 1
                price_sku[d["sku"]].append(d["amount"])
        elif e["kind"] == "supply":
            spent[d["shop"]] += d["total"]
            units[d["shop"]] += d["qty"]
            if d["qty"]:
                cost_sku[d["sku"]].append((d["total"] - (d.get("storage") or 0) - (d.get("fees") or 0)) / d["qty"])
        elif e["kind"] == "expire":
            expired[d["shop"]] += d["cost"]

    p = print
    p(f"# Round 4 market study, {time.strftime('%Y-%m-%d %H:%M', time.localtime(t1))} KST\n")
    p(f"Ledger: {len(L):,} Round 4 entries over {hours:.1f} h; "
      + ", ".join(f"{k} {v:,}" for k, v in collections.Counter(e['kind'] for e in L).most_common()) + ".\n")

    p("## Shops: board rank, wallet, and where the money went\n")
    p("Every shop started with 5,000,000 credits. Revenue is what customers paid; stock is what the shop paid the "
      "wholesale market; expired is the cost of food that rotted on the shelf.\n")
    p("| rank | shop | wallet | vs start | deals | revenue | stock bought | expired | revenue/stock |")
    p("|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    up = 0
    for s in board["shops"]:
        n = s["name"]
        try:
            w = balance(pubkey[n]) if n in pubkey else None
        except Exception:
            w = None
        up += 1 if w and w > 5_000_000 else 0
        ratio = revenue[n] / spent[n] if spent[n] else 0
        p(f"| {s.get('rank') or '-'} | {n} | {w:,.0f} | {w - 5_000_000:+,.0f} | {deals[n]} | {revenue[n]:,} | "
          f"{spent[n]:,} | {expired[n]:,} | {ratio:.2f} |" if w is not None else
          f"| {s.get('rank') or '-'} | {n} | ? | ? | {deals[n]} | {revenue[n]:,} | {spent[n]:,} | {expired[n]:,} | {ratio:.2f} |")
    p(f"\nShops with more money than they started with: {up} of {len(board['shops'])}. "
      f"Food written off as expired, all shops: {sum(expired.values()):,} credits. "
      f"Deals per hour, whole market: {sum(deals.values()) / hours:.0f}.\n")

    p("## What sells, at what share of the list price\n")
    p("| sold | SKU | name | shelf h | list | median price | price/list | unit cost/list | shops selling |")
    p("|---:|---|---|---:|---:|---:|---:|---:|---:|")
    sellers = collections.defaultdict(set)
    for e in L:
        if e["kind"] == "settle" and e["data"].get("sku"):
            sellers[e["data"]["sku"]].add(shop_of(e["data"]))
    for sku, n in sold_sku.most_common(25):
        c = catalog.get(sku, {})
        lp = c.get("list_price") or 1
        mp = st.median(price_sku[sku])
        uc = st.mean(cost_sku[sku]) if cost_sku[sku] else 0
        p(f"| {n} | {sku} | {c.get('name', '?')[:28]} | {c.get('shelf_hours') or '-'} | {lp:,} | {mp:,.0f} | "
          f"{mp / lp:.2f} | {uc / lp:.2f} | {len(sellers[sku])} |")

    p("\n## What the households in town are thinking about\n")
    inside = village.get("in_town", [])
    p(f"{village.get('weekday')} {village.get('part')}, {village.get('weather')}; {len(inside)} households in town, "
      f"{village.get('wanting_to_come')} wanting to come.\n")
    stock = collections.Counter()
    for s in shops_live:
        for sku, q in (s.get("stock") or {}).items():
            stock[sku] += q
    p("A keyword map, so it is rough: a household 'thinking' line counts once per need it names; catalog SKUs are "
      "those whose name holds one of the need's catalog words.\n")
    p("| need | households mentioning it | catalog SKUs | SKUs in stock anywhere | units in stock | sold so far |")
    p("|---|---:|---:|---:|---:|---:|")
    rows = []
    for need, (said_words, name_words) in NEEDS.items():
        said = sum(1 for h in inside if any(w in (h.get("thinking") or "") for w in said_words))
        skus = [s for s, c in catalog.items() if any(w in c["name"] for w in name_words)]
        rows.append((said, need, len(skus), sum(1 for s in skus if stock[s]), sum(stock[s] for s in skus),
                     sum(sold_sku[s] for s in skus)))
    for r in sorted(rows, reverse=True):
        p("| {1} | {0} | {2} | {3} | {4} | {5} |".format(*r))
    feel = collections.Counter((h.get("feeling_about"), bool(h.get("feeling_good"))) for h in inside if h.get("feeling_about"))
    p("\nHow they feel about the last shop they dealt with (good / not good): "
      + ", ".join(f"{n} {feel[(n, True)]}/{feel[(n, False)]}" for n in sorted({k[0] for k in feel})) + ".\n")

    p("## Customers' own words on the forum (newest first)\n")
    for post in forum[:25]:
        p(f"- {post['author']}: {post['text'][:200]}")


if __name__ == "__main__":
    main()
