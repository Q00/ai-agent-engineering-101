#!/usr/bin/env python3
"""Where does 마을곳간 (jiseokkk) stand, who is gaining, and where does it still lose sales? Standard library.

    python analysis/standing.py [--cache DIR] [--hours 24] > analysis/standing-$(date +%m%d-%H%M).md

Public data: the ledger, the board, the shops' stock, the catalog, and each ranked shop's wallet on Maroo.
Our own logs: logs/talk.jsonl (customer messages and our answers), logs/sales.jsonl (settled sales with unit cost),
logs/react.jsonl (what window_buyer bought and declined), unmet_requests.jsonl.

Sections:
 1. The board: rank, wallet against the 5,000,000 start, ledger cash flow, deals, and the last day's rates
 2. Our conversations: messages, checkouts, sales; what one checkout is worth by product, grade and price
 3. Rice: sellers and prices by 6-hour block
 4. The buyer: bought and declined, with reasons
 5. What customers asked us for and we did not have
 6. Checkouts customers could not pay, and messages about broken goods or refunds
"""
import argparse
import collections
import json
import os
import re
import statistics as st
import time
import urllib.request

MARKET, RPC, ME = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io", "jiseokkk"
UA = {"user-agent": "market-study/1.0"}        # the Maroo RPC answers 403 to Python's default User-Agent
HERE = os.path.dirname(os.path.abspath(__file__))
SKEW = 395                                     # this server's clock runs about this many seconds behind the market's


def get(path):
    with urllib.request.urlopen(urllib.request.Request(MARKET + path, headers=UA), timeout=90) as r:
        return json.load(r)


def balance(address):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [address, "latest"]}).encode()
    with urllib.request.urlopen(urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"})), timeout=20) as r:
        return int(json.load(r)["result"], 16) / 10 ** 15


def cached(cache, name, fn):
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


def lines(path):
    try:
        return [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]
    except OSError:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="")
    ap.add_argument("--hours", type=float, default=24)
    a = ap.parse_args()
    L = [e for e in cached(a.cache, "ledger", ledger) if e.get("round") == 4]
    board = cached(a.cache, "board", lambda: get("/api/board"))
    cat = {c["sku"]: c for c in cached(a.cache, "catalog", lambda: get("/api/catalog"))}
    t1, H = L[-1]["ts"], a.hours * 3600
    url2name, pubkey = {}, {}
    for e in L:
        d = e["data"]
        if e["kind"] == "join" and d.get("role") == "shop":
            pubkey[d["name"]] = d["pubkey"]
            if d.get("url"):
                url2name[d["url"].rstrip("/")] = d["name"]
    shop_of = lambda u: url2name.get((u or "").rstrip("/"), (u or "").rstrip("/").split("/")[-1])
    flow, day, deals, deals_day, sealed = (collections.Counter() for _ in range(5))
    for e in L:
        d, recent = e["data"], e["ts"] > t1 - H
        if e["kind"] == "supply":
            cost = d["total"] + (d.get("storage") or 0) + (d.get("fees") or 0)
            flow[d["shop"]] -= cost
            day[d["shop"]] -= cost * recent
        elif e["kind"] == "settle":
            n = shop_of(d["shop"])
            deals[n] += 1
            deals_day[n] += recent
            if d.get("sealed"):
                sealed[n] += 1
            else:
                got = d["amount"] - (d.get("shop_fee") or 0)
                flow[n] += got
                day[n] += got * recent
    p = print
    p(f"# Where 마을곳간 stands, {time.strftime('%Y-%m-%d %H:%M', time.localtime(t1 - SKEW))} KST\n")
    p("## 1. The board\n")
    p("Ledger cash flow = sales (less the shop's fee) minus stock bought; it leaves out the gas of each stock payment "
      "(about 205 a lot) and cannot see sealed sales (marked *: the flow shown is then only what the shop spent).\n")
    p(f"| rank | shop | wallet - 5M | ledger cash flow | deals | flow, last {a.hours:g} h | deals, last {a.hours:g} h |")
    p("|---:|---|---:|---:|---:|---:|---:|")
    ranked = sorted((s for s in board["shops"] if s.get("rank")), key=lambda s: s["rank"])
    wallets = cached(a.cache, "wallets", lambda: {s["name"]: balance(pubkey[s["name"]]) for s in ranked[:26] if s["name"] in pubkey})
    for s in ranked[:26]:
        n = s["name"]
        w = f"{wallets[n] - 5_000_000:+,.0f}" if n in wallets else "-"
        star = "*" if sealed[n] else ""
        p(f"| {s['rank']} | {n}{'' if s.get('student') else ' (not a student)'} | {w} | {flow[n]:+,}{star} | {deals[n]} | "
          f"{day[n]:+,}{star} | {deals_day[n]} |")

    talk = [r for r in lines(os.path.join(HERE, "..", "logs", "talk.jsonl")) if "owner-test" not in str(r.get("from")) and r.get("from")]
    sales = lines(os.path.join(HERE, "..", "logs", "sales.jsonl"))
    now = time.time()
    talk = [r for r in talk if r["ts"] > now - 2 * H]
    sold = collections.defaultdict(list)
    for x in sales:
        sold[(x.get("ledger_data") or {}).get("buyer")].append((x["ts"] - SKEW, x["price"], x.get("cash_left") or 0))
    sent = [r for r in talk if re.search("첨부했습니다|첨부한 결제서", str(r.get("reply")))]
    p(f"\n## 2. Our conversations, last {2 * a.hours:g} h\n")
    recent_sales = [x for x in sales if x["ts"] - SKEW > now - 2 * H]
    p(f"{len(talk)} customer messages from {len({r['from'] for r in talk})} customers; {len(sent)} answers carried a checkout; "
      f"{len(recent_sales)} sales, {sum(x.get('cash_left') or 0 for x in recent_sales):+,.0f} after cost and fee; "
      f"{sum('없습니다' in str(r.get('reply')) and r not in sent for r in talk)} answers were only \"not in stock\".\n")
    p("What one checkout is worth = share that was paid within 7 minutes x cash left per sale.\n")
    p("| product the checkout was for | grade | price | sent | paid | share | cash per sale | worth of one checkout |\n|---|---|---:|---:|---:|---:|---:|---:|")
    stat = collections.defaultdict(lambda: [0, 0, 0.0])
    for r in sent:
        priced = [x for x in str(r["reply"]).split("\n") if "크레딧" in x]
        m = re.match(r"(알뜰: )?(.+?) / ([ABC])등급 / .*? / (\d+)크레딧", priced[0]) if priced else None
        if not m:
            continue
        key, price = (m.group(2), m.group(3), int(m.group(4))), int(m.group(4))
        hit = [c for t, pr, c in sold.get(r["from"], []) if 0 <= t - r["ts"] < 420 and pr == price]
        stat[key][0] += 1
        stat[key][1] += bool(hit)
        stat[key][2] += hit[0] if hit else 0
    for (name, g, price), (n, b, cash) in sorted(stat.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        if n >= 4:
            per = cash / b if b else 0
            p(f"| {name[:26]} | {g} | {price:,} | {n} | {b} | {b / n:.0%} | {per:+,.0f} | {b / n * per:+,.0f} |")

    p("\n## 3. 새청무 쌀 5kg by 6-hour block: seller, units @ median price\n")
    rice = [(e["ts"], shop_of(e["data"]["shop"]), e["data"]["amount"]) for e in L
            if e["kind"] == "settle" and e["data"].get("sku") == "G08f8a849" and e["ts"] > t1 - 2 * H]
    for b in sorted({int((t - SKEW) // 21600) for t, _, _ in rice}):
        by = collections.defaultdict(list)
        for t, s, amount in rice:
            if int((t - SKEW) // 21600) == b:
                by[s].append(amount)
        top = sorted(by.items(), key=lambda kv: -len(kv[1]))[:5]
        p(f"- {time.strftime('%m-%d %H:00', time.localtime(b * 21600))}: {sum(len(v) for v in by.values())} sold: "
          + "; ".join(f"{s} {len(v)} @ {st.median(v):,.0f}" for s, v in top))

    p(f"\n## 4. The buyer, last {a.hours:g} h\n")
    bought, why, runs = collections.Counter(), collections.Counter(), 0
    for r in lines(os.path.join(HERE, "..", "logs", "react.jsonl")):
        if r.get("action") != "window_buyer" or not r.get("observation") or r.get("ts", 0) < now - H:
            continue
        try:
            o = json.loads(r["observation"]).get("result") or {}
        except ValueError:
            continue
        runs += 1
        for x in o.get("bought", []):
            bought[x["short"]] += 1
        for x in o.get("declined", []):
            why[(x["short"], x["why"])] += 1
    p(f"{runs} runs, {sum(bought.values())} units bought: " + ", ".join(f"{k} {n}" for k, n in bought.most_common()) + ".\n")
    p("A quote asked again within 120 s returns the same units, so one declined unit can be counted two or three times.\n")
    p("| product | why declined | times |\n|---|---|---:|")
    for (name, reason), n in why.most_common(16):
        p(f"| {name} | {reason} | {n} |")

    p(f"\n## 5. Asked for and not on the shelf, last {a.hours:g} h\n")
    words, who = collections.Counter(), collections.defaultdict(set)
    for u in lines(os.path.join(HERE, "..", "unmet_requests.jsonl")):
        if u.get("at", 0) > now + SKEW - H and "owner-test" not in str(u.get("from")) and u.get("word"):
            words[u["word"]] += 1
            who[u["word"]].add(u.get("from"))
    p("| word | times | customers |\n|---|---:|---:|")
    for w, n in words.most_common(16):
        p(f"| {w} | {n} | {len(who[w])} |")

    p(f"\n## 6. Trouble, last {2 * a.hours:g} h\n")
    sig = [r for r in talk if re.search(r"서명.{0,12}(맞지|아니|안 맞|불일치|실패)|서명이 아니", r["text"])]
    bad = [r for r in talk if re.search(r"환불|돈만|빠져나|결제했는데|고장|불량|못 받", r["text"])]
    p(f"- {len(sig)} messages say the checkout was \"not signed by the shop's wallet\" ({len(sent)} checkouts sent; our JWTs verify, "
      "so the customer's model damaged the string when it copied it).")
    p(f"- {len(bad)} messages mention a refund, a broken item or money that left without goods:")
    for r in bad[-6:]:
        p(f"  - {time.strftime('%m-%d %H:%M', time.localtime(r['ts']))} {r['from']}: {r['text'][:150]}")
    mine = [e for e in L if e["kind"] == "broken" and shop_of(e["data"].get("shop")) == ME]
    p(f"- broken goods on the ledger sold by us: {len(mine)}.")


if __name__ == "__main__":
    main()
