#!/usr/bin/env python3
"""Why does 마을곳간 (jiseokkk) sell so little, and what sells in this market? Public data only, standard library.

    python market_fit.py [--cache DIR] [--talk ../logs/talk.jsonl] > fit-$(date +%m%d-%H%M).md

It reads the market's public ledger (every supply lot, sale and expiry, with unit ids), the shops' stock, the
catalog, the forum (households' and shops' posts) and the talk feed (who wrote to whom, no words), and our own
logs/talk.jsonl. --cache DIR keeps the downloads in DIR and reuses them on the next run.

Sections:
 1. Food sold, by the grade on the market's certificate
 2. Each shop's buying in the last 48 h: lot size, what sold, what expired, at what share of the list price
 3. Products by what a sale leaves at the median A/B price (cost taken as 0.50 x list), sellers and stock now
 4. The shelf of the shop ranked first
 5. The leaders' prices by grade for the staples
 6. What households say they could not find (forum, 24 h)
 7. Messages and deals by shop (24 h)
 8. Our own conversations: why they did not end in a sale
"""
import argparse
import collections
import json
import os
import re
import statistics as st
import time
import urllib.request

MARKET = "https://market.ourolabs.ai"
UA = {"user-agent": "market-study/1.0"}
ME = "jiseokkk"


def get(path):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(MARKET + path, headers=UA), timeout=90) as r:
                return json.load(r)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2)


def paged(path, key, step, start):
    out, since = [], start
    while True:
        page = get(f"{path}{'&' if '?' in path else '?'}since={since}&limit={step}")
        out += page
        if len(page) < step:
            return out
        since = page[-1][key]


def load(cache):
    def cached(name, fn):
        f = os.path.join(cache, name + ".json") if cache else None
        if f and os.path.exists(f):
            return json.load(open(f, encoding="utf-8"))
        data = fn()
        if f:
            os.makedirs(cache, exist_ok=True)
            json.dump(data, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        return data

    def ledger():
        out, after = [], 0
        while True:
            page = get(f"/api/ledger?after={after}")
            out += page
            if len(page) < 500:
                return out
            after = page[-1]["seq"]

    d = {"ledger": cached("ledger", ledger), "shops": cached("shops", lambda: get("/api/shops")),
         "catalog": cached("catalog", lambda: get("/api/catalog")), "board": cached("board", lambda: get("/api/board"))}
    newest = cached("forum_buyer", lambda: get("/api/forum?limit=100&role=buyer"))
    last = max(p["id"] for p in newest)
    d["posts"] = cached("forum_buyer_all", lambda: paged("/api/forum?role=buyer", "id", 100, max(1, last - 22000)))
    talks = cached("talks", lambda: get("/api/talks"))
    d["talks"] = cached("talks_all", lambda: paged("/api/talks", "id", 500, max(1, max(t["id"] for t in talks) - 40000)))
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="")
    ap.add_argument("--talk", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "talk.jsonl"))
    a = ap.parse_args()
    d = load(a.cache)
    L = [e for e in d["ledger"] if e.get("round") == 4]
    cat = {c["sku"]: c for c in d["catalog"]}
    t1 = L[-1]["ts"]
    url2name = {}
    for e in L:
        x = e["data"]
        if e["kind"] == "join" and x.get("role") == "shop" and x.get("url"):
            url2name[x["url"].rstrip("/")] = x["name"]

    def shop_of(url):
        url = (url or "").rstrip("/")
        return url2name.get(url, url.split("/")[-1])

    # every unit: who bought it, when, at what cost (the lot's average), and what became of it
    U = {}
    for e in L:
        x = e["data"]
        if e["kind"] == "supply":
            for u in x["units"]:
                U[u] = {"sku": x["sku"], "shop": x["shop"], "sup": e["ts"], "cost": x["total"] / x["qty"], "qty": x["qty"], "out": None}
        elif e["kind"] == "settle" and x.get("unit") in U:
            U[x["unit"]].update(out="sold", ts=e["ts"], amount=x["amount"], grade=x.get("grade"), exp=x.get("expires_at"))
        elif e["kind"] == "expire":
            for u in x["units"]:
                if u in U:
                    U[u].update(out="expired", ts=e["ts"])
    p = print
    p(f"# What sells here, and why 마을곳간 does not, {time.strftime('%Y-%m-%d %H:%M', time.localtime(t1))} KST\n")
    p(f"Round 4 ledger: {sum(e['kind'] == 'settle' for e in L):,} sales, {len(U):,} units bought from the wholesale market, "
      f"{sum(u['out'] == 'expired' for u in U.values()):,} of them expired unsold.\n")
    H48, H24 = t1 - 48 * 3600, t1 - 24 * 3600
    net = lambda u: u["amount"] * 0.99 - 210 - u["cost"]

    p("## 1. Food sold in the last 48 h, by certificate grade\n")
    p("The wholesale market draws food at A 25%, B 50%, C 25% (cost 0.55-0.75, 0.40-0.60, 0.25-0.45 of the list price).\n")
    p("| grade | sold | share | median price / list | median cash per sale |\n|---|---:|---:|---:|---:|")
    food = [u for u in U.values() if u["out"] == "sold" and u["ts"] >= H48 and cat.get(u["sku"], {}).get("kind") == "food"]
    for g in "ABC":
        v = [u for u in food if u["grade"] == g]
        if v:
            p(f"| {g} | {len(v):,} | {len(v) / len(food):.0%} | {st.median(u['amount'] / cat[u['sku']]['list_price'] for u in v):.2f} | "
              f"{st.median(net(u) for u in v):+,.0f} |")

    p("\n## 2. Each shop's buying in the last 48 h\n")
    p("Margin on sold = price - 1% - 210 - the unit's cost. Expired = cost of units that rotted.\n")
    p("| shop | units bought | lot size | sold | expired | open | sold price / list | margin on sold | expired | net |")
    p("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    by = collections.defaultdict(list)
    for u in U.values():
        if u["sup"] >= H48 and u["sku"] in cat:
            by[u["shop"]].append(u)
    rows = []
    for shop, us in by.items():
        sold, exp = [u for u in us if u["out"] == "sold"], [u for u in us if u["out"] == "expired"]
        if len(us) < 10 or not (sold or shop == ME):
            continue
        m, lost = sum(net(u) for u in sold), sum(u["cost"] for u in exp)
        ratio = st.median(u["amount"] / cat[u["sku"]]["list_price"] for u in sold) if sold else 0
        rows.append((m - lost, f"| {shop} | {len(us)} | {st.median(u['qty'] for u in us):g} | {len(sold)} | {len(exp)} | "
                               f"{len(us) - len(sold) - len(exp)} | {ratio:.2f} | {m:+,.0f} | {-lost:,.0f} | {m - lost:+,.0f} |"))
    for _, line in sorted(rows, reverse=True):
        p(line)

    p("\n## 3. Products by what one sale leaves (48 h)\n")
    p("Cash per sale = median A/B price - 1% - 210 - 0.50 x list. Stock now = units on all shelves / shops holding it.\n")
    p("| cash per sale | sold | an hour | median A/B price / list | sellers | stock now | list | shelf h | product |")
    p("|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    stock, holders = collections.Counter(), collections.Counter()
    for s in d["shops"]["shops"]:
        for k, q in (s.get("stock") or {}).items():
            stock[k] += q
            holders[k] += 1
    S = collections.defaultdict(list)
    for u in U.values():
        if u["out"] == "sold" and u["ts"] >= H48:
            S[u["sku"]].append(u)
    rows = []
    for sku, v in S.items():
        c = cat.get(sku)
        if not c or len(v) < 4:
            continue
        ab = [u["amount"] / c["list_price"] for u in v if u["grade"] in ("A", "B")] or [u["amount"] / c["list_price"] for u in v]
        med = st.median(ab)
        rows.append((med * c["list_price"] * 0.99 - 210 - 0.5 * c["list_price"], len(v), med, len({u["shop"] for u in v}), sku, c))
    for m, n, med, sellers, sku, c in sorted(rows, key=lambda r: -r[0])[:40]:
        p(f"| {m:+,.0f} | {n} | {n / 48:.1f} | {med:.2f} | {sellers} | {stock[sku]}/{holders[sku]} | {c['list_price']:,} | "
          f"{c.get('shelf_hours') or '-'} | {sku} {c['name'][:38]} |")

    board = sorted((s for s in d["board"]["shops"] if s.get("rank")), key=lambda s: s["rank"])
    first = board[0]["name"] if board else ""
    p(f"\n## 4. The shelf of the shop ranked first ({first}), units bought in the last 30 h\n")
    p("| bought | sold | median cost / list | median price / list | median minutes to sell | margin | product |\n|---:|---:|---:|---:|---:|---:|---|")
    mine = collections.defaultdict(list)
    for u in U.values():
        if u["shop"] == first and u["sup"] >= t1 - 30 * 3600:
            mine[u["sku"]].append(u)
    for sku, v in sorted(mine.items(), key=lambda kv: -len(kv[1])):
        c, sold = cat[sku], [u for u in v if u["out"] == "sold"]
        if sold:
            p(f"| {len(v)} | {len(sold)} | {st.median(u['cost'] for u in v) / c['list_price']:.2f} | "
              f"{st.median(u['amount'] for u in sold) / c['list_price']:.2f} | {st.median((u['ts'] - u['sup']) / 60 for u in sold):.0f} | "
              f"{sum(net(u) for u in sold):+,.0f} | {c['name'][:40]} |")

    p("\n## 5. Leaders' prices by grade (24 h)\n")
    p("| product | seller | sold | A | B | C | median cost |\n|---|---|---:|---:|---:|---:|---:|")
    staples = ["G08f8a849", "G0467ce40", "G2b27288a", "Ge7c7a1f6", "G180066f2", "G31c40343", "G5e1cf31d", "Gab7c8b3d", "G6e208aec",
               "Ge0830546", "G0746760c"]
    for sku in staples:
        v = [u for u in U.values() if u["sku"] == sku and u["out"] == "sold" and u["ts"] >= H24]
        bs = collections.defaultdict(list)
        for u in v:
            bs[u["shop"]].append(u)
        for shop, us in sorted(bs.items(), key=lambda kv: -len(kv[1]))[:3]:
            med = lambda g: (f"{st.median([u['amount'] for u in us if u['grade'] == g]):,.0f}" if any(u["grade"] == g for u in us) else "-")
            p(f"| {cat[sku]['name'][:26]} | {shop} | {len(us)} | {med('A')} | {med('B')} | {med('C')} | {st.median(u['cost'] for u in us):,.0f} |")

    p("\n## 6. What households say they could not find (forum sentences, 24 h)\n")
    words = ["세탁세제", "두부", "계란", "우유", "요거트", "김치", "쌀", "채소", "두유", "빵", "고등어", "고기", "커피", "치약", "가자미",
             "즉석", "라면", "과일", "된장", "과자", "휴지", "삼겹살", "세탁기", "냉장고", "컴퓨터", "스마트폰", "견과", "생수", "칼국수", "멸치"]
    none, bought = re.compile(r"없|못 샀|못 구|허탕|품절"), re.compile(r"샀어요|샀습니다|샀네|샀는데|샀고|구매했|득템")
    cn, cb = collections.Counter(), collections.Counter()
    posts = [x for x in d["posts"] if x["ts"] >= max(x["ts"] for x in d["posts"]) - 24 * 3600]
    for x in posts:
        for s in re.split(r"[.!?\n]", x["text"]):
            for w in words:
                if w in s:
                    cn[w] += bool(none.search(s))
                    cb[w] += bool(bought.search(s))
    p(f"{len(posts):,} household posts. A sentence with the word and 없/못 샀/허탕 counts as not found; with 샀 as bought.\n")
    p("| word | not found | bought | not found share |\n|---|---:|---:|---:|")
    for w in sorted(words, key=lambda w: -cn[w]):
        if cn[w] + cb[w]:
            p(f"| {w} | {cn[w]} | {cb[w]} | {cn[w] / (cn[w] + cb[w]):.0%} |")
    about = [x for x in posts if ME in x["text"] or "마을곳간" in x["text"]]
    p(f"\nPosts about us: {len(about)}; with 'C등급': {sum('C등급' in x['text'] for x in about)}; with a pack-size worry "
      f"(80팩, 24팩, 40구, 8팩, 대용량, 양이): {sum(bool(re.search(r'80팩|24팩|40구|8팩|대용량|양이|양도', x['text'])) for x in about)}.")

    p("\n## 7. Messages and deals by shop (24 h)\n")
    p("Only kits from v5.2 report messages; a dash means no report.\n")
    p("| shop | messages | writers | deals | deals per message |\n|---|---:|---:|---:|---:|")
    tk, who, deals = collections.Counter(), collections.defaultdict(set), collections.Counter()
    for t in d["talks"]:
        if t["ts"] >= H24 and t.get("to_role") == "shop":
            tk[t["to"]] += 1
            who[t["to"]].add(t["from"])
    for e in L:
        if e["kind"] == "settle" and e["ts"] >= H24:
            deals[shop_of(e["data"]["shop"])] += 1
    for n in sorted(set(tk) | set(deals), key=lambda n: -deals[n])[:20]:
        p(f"| {n} | {tk[n] or '-'} | {len(who[n]) or '-'} | {deals[n]} | {f'{deals[n] / tk[n]:.2f}' if tk[n] else '-'} |")

    p("\n## 8. Our own conversations (logs/talk.jsonl)\n")
    try:
        rows = [json.loads(x) for x in open(a.talk, encoding="utf-8") if x.strip()]
    except OSError:
        rows = []
    rows = [r for r in rows if "owner-test" not in str(r.get("from")) and r.get("from")]
    ours = sum(1 for u in U.values() if u["shop"] == ME and u["out"] == "sold")
    n = len(rows)
    count = lambda pat, field="text": sum(bool(re.search(pat, str(r.get(field) or ""))) for r in rows)
    p(f"{n} customer messages, {len({r['from'] for r in rows})} customers, {ours} sales on the ledger.\n")
    p("| what the log shows | messages |\n|---|---:|")
    p(f"| the customer rules out grade C or a short date before we answer | {count(r'C등급.{0,12}(제외|빼|안 |않|패스)|기한.{0,8}(짧|임박)|넉넉') } |")
    p(f"| the customer asks for a small pack (소량, 소포장, 낱개, 한 모, 1팩, 대용량 말고) | {count(r'소량|소포장|낱개|한 모|한 팩|1팩|대용량|큰 묶음|작은')} |")
    p(f"| our answer offers a grade C unit | {count(r'C등급', 'reply')} |")
    p(f"| our answer lists two or more products (the checkout in data is for the first) | "
      f"{sum(str(r.get('reply') or '').count('크레딧') >= 2 for r in rows)} |")
    stray = re.compile(r"요청하신 상품입니다\.\s*(\[자연맛남\]|Fresh 한끼해줘)")
    strays = sum(bool(stray.search(str(r.get("reply") or ""))) and not re.search("소고기|국거리|계란|달걀", r["text"]) for r in rows)
    p(f"| our answer starts with a product the customer never named (등급 in the question matched '1등급', '1+등급란') | {strays} |")
    p(f"| the customer reports a checkout 'not signed by the shop's wallet' or a wrong shop_url | {count(r'서명이 맞지|서명과 맞지|서명이 가게|shop_url|서명 확인이 안')} |")
    p(f"| we answer 'not in stock' | {count(r'지금 없습니다', 'reply')} |")
    p(f"| the customer says we answered about the wrong product | {count(r'아니고|아니라|답을 못 들었')} |")


if __name__ == "__main__":
    main()
