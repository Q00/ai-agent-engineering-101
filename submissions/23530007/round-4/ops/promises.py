#!/usr/bin/env python3
"""Promises to customers: "it will be here in N minutes" must come true (owner 12-02 11:55 KST).

Owner: "사람들한테 몇 분 뒤에 구매 가능하다고 했으면 꼭 그걸 지켜줘. A나 B로. 그리고 미안하다고 조금 더 깎아줘."

Until 12-02 11:05 the handler answered every missing word with "아쉽게도 ○○는 지금 없어요. 약 N분 뒤 입고되면 신선한 걸로
챙겨 드릴게요": 678 times to 254 customers in 48 h, for anything (soy milk 36, yogurt 21, eggs 21, flounder 20, milk 18, but
also detergent, which the market does not carry, and words that are no product at all). Nothing was bought because of it;
32% of those customers came back within 3 h. Task #449 removed the line. This file makes a promise something the shop
does:

  state/promises.json   {"built_at", "customers": {name: [{"word", "sku", "name", "t", "can"}]}, "skus": {sku: {"n", "last"}}}
     who is waiting for what (last HOURS hours), from the old promise line in state/replies.jsonl and from
     state/promise_log.jsonl ({"t", "who", "sku"}; the handler writes it when it makes a promise, agent task). A word is
     tied to the catalog SKU with that word in its name that the market buys most (3+ sales in 72 h); "can" is false when
     there is no such SKU or the owner does not buy it (depth.no_buy_owner, food that keeps under 48 h and is not on
     perish_off.allow): those customers get the apology and the discount, not the item. A promise ends when the
     customer bought that SKU from us or after HOURS.
  ops/depth.py reads "skus": a promised SKU we can buy holds at least 1 fresh (A/B) unit (2 when 4+ customers wait) and
  comes first in state/draw_order.json with "must": true (restock buys the first A/B unit that is fresh enough).
  The handler reads "customers": a waiting customer is greeted with an apology and params.promise.discount more off.

    .venv/bin/python ops/promises.py      build and print
"""
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

HOURS = 24
OLD_LINE = re.compile(r"아쉽게도 (.+?)[은는] 지금 없어요\. 약 (\d+)분 뒤 입고")
STOP = {"주시고", "사장님", "먹을", "방금", "다시", "것만", "지금", "공용", "있는", "없는", "그럼", "혹시", "오늘", "내일", "이번", "가게", "물건", "상품", "가격"}


PROBE = "운영점검-약속"
SAD_PROBE = "운영점검-아쉬움"                          # ops/tasks.py asks as a customer in "sad" (agent task)                                   # ops/tasks.py promise_probe asks the live handler under this name


def sku_for(word, names, sales):
    """The catalog SKU a customer most likely meant by this word: the one with the word in its name that the market
    buys most (3+ sales in 72 h); None for a word that is no product here."""
    best = None
    for w in [x for x in re.split(r"[·/,\s]+", word) if len(x) >= 2 and x not in STOP]:
        for sku, name in names.items():
            if w in name and sales[sku] >= 3 and (best is None or sales[sku] > sales[best]):
                best = sku
    return best


SAD_HOURS = 48


def sad_rows(cfg, now, cat):
    """Owner 12-02 18:30 "1번 진행해줘": customers whose LAST feeling about our shop (/api/village, feelings table) is
    bad wait like a promised customer - the item they asked us for last is bought first (A/B) and when they come back
    they get the apology and the extra discount. 100 of 248 customers left with a bad feeling; of 88 returns after a bad
    feeling 47 turned good, and buyers leave a good feeling 66-83% of the time. The item is the catalog SKU named in
    their last question to us before that feeling (sku_for on its words); with none, an entry that cannot be brought
    (apology and discount only). Ends with a later good feeling, a purchase of that SKU, or after SAD_HOURS."""
    db = market_db.connect(cfg)
    try:
        last = {}
        for name, at, good in db.execute("select name, feeling_at, good from feelings where shop=? and feeling_at>=? "
                                          "order by feeling_at", (cfg["name"], now - SAD_HOURS * 3600)):
            last[name] = (at, good)
        sales = Counter()
        for r in db.execute("select data from ledger where kind='settle' and ts>=?", (now - 72 * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            if (d.get("sku") or d.get("item")) and not market_db.is_probe(d.get("buyer")):
                sales[d.get("sku") or d.get("item")] += 1
    finally:
        db.close()
    sad = {n: at for n, (at, good) in last.items() if not good and not market_db.is_probe(n)}
    if not sad:
        return []
    names = {s: str(v[0]) for s, v in cat.items() if (v[3] == "food" or (v[2] or 0) < 30000)}
    asked = {}
    for x in market_db.jsonl(cfg["dir"] / "state" / "replies.jsonl")[-12000:]:
        who = x.get("who")
        if who in sad and (x.get("t") or 0) <= sad[who] + 60:
            asked[who] = (x.get("t") or 0, str(x.get("q") or ""))
    nw = {s: [w for w in re.split(r"[^가-힣A-Za-z0-9]+", n) if len(w) >= 2] for s, n in names.items() if sales[s] >= 3}
    out = []
    for who, at in sad.items():
        t, q = asked.get(who, (at, ""))
        sku = None                                                 # the first asked word that is a whole word of a
        for w in re.split(r"[^가-힣A-Za-z0-9]+", q):               # product name (particle cut); the best seller of those
            w = PART.sub("", w)
            if len(w) < 2 or w in STOP or w in SAD_STOP:
                continue
            hit = [s for s, ws in nw.items() if w in ws]
            if hit:
                sku = max(hit, key=lambda s: sales[s])
                break
        out.append((at, who, str(cat[sku][0])[:20] if sku else "지난 방문", sku))
    return out


SAD_STOP = {"냉장", "냉동", "국내산", "국산", "신선", "무가당", "대용량", "가정용", "제철과일", "당일수확", "무료배송"}
PART = re.compile(r"(으로|이나|에서|하고|이랑|까지|부터|처럼|만큼|을|를|이|가|은|는|도|랑|나|과|와|의|로|에|만)$")


def build(cfg, now=None):
    now = now or time.time()
    params = S.read_json(OPS / "params.json", {}) or {}
    dp = params.get("depth") or {}
    nb = set(dp.get("no_buy_owner") or [])
    allow = set(((dp.get("flow") or {}).get("perish_off") or {}).get("allow") or [])
    anyc = bool((params.get("promise") or {}).get("any_catalog"))
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        ours = {u for (u,) in db.execute("select url from shops where name=?", (cfg["name"],))} | {cfg["name"]}
        sales, bought = Counter(), defaultdict(list)
        for r in db.execute("select ts, data from ledger where kind='settle' and ts>=?", (now - 72 * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            sku = d.get("sku") or d.get("item")
            if not sku or market_db.is_probe(d.get("buyer")):
                continue
            sales[sku] += 1
            if d.get("shop") in ours:
                bought[d.get("buyer")].append((r["ts"], sku))
    finally:
        db.close()
    names = {s: str(v[0]) for s, v in cat.items() if (v[3] == "food" or (v[2] or 0) < 30000)}
    rows = []                                                      # (t, who, word, sku)
    for x in market_db.jsonl(cfg["dir"] / "state" / "replies.jsonl")[-12000:]:
        t, who = x.get("t") or 0, x.get("who")
        if t < now - HOURS * 3600 or not who or market_db.is_probe(who):
            continue
        for m in OLD_LINE.finditer(str(x.get("a") or "")):
            rows.append((t, who, m.group(1).strip(), None))
    for x in market_db.jsonl(cfg["dir"] / "state" / "promise_log.jsonl")[-4000:]:
        if (x.get("t") or 0) >= now - HOURS * 3600 and x.get("who") and x.get("sku") in cat and not market_db.is_probe(x["who"]):
            rows.append((x["t"], x["who"], str(cat[x["sku"]][0])[:20], x["sku"]))
    # 12-02 19:15: bad-feeling customers go to "skus" (bought first) and "sad", NOT to "customers": the handler answers a
    # customer in "customers" with the promised SKU only, whatever they ask (tools/shop_a2a pm_run), so a returning
    # customer who asked for tofu got only eggs (the phrase test fell 30 -> 13 of 33 when a probe landed there)
    sad = sad_rows(cfg, now, cat)
    sad_who = {r[1] for r in sad}
    cust, skus = defaultdict(dict), {}
    for t, who, word, sku in sorted(rows) + [(r[0], r[1], r[2], r[3]) for r in sorted(sad)]:
        is_sad = who in sad_who and (t, who, word, sku) in set(sad)
        sku = sku or sku_for(word, names, sales)
        if sku and any(ts > t and s == sku for ts, s in bought.get(who, [])):
            continue                                               # kept: the customer bought it from us afterwards
        hrs = (cat.get(sku) or (None,) * 5)[4] if sku else None
        # owner 12-03 14:00 "취급하지 않으면 들이면 되는거 아니야?": with params.promise.any_catalog every catalog SKU can be
        # promised (ops/depth.py lifts it from depth.no_buy while promised); only words with no catalog SKU cannot
        can = bool(sku) and (anyc or (sku not in nb and not (hrs and hrs < 48 and sku not in allow)))
        # owner 12-05 00:10 "가구는 이제 다루지 말고": furniture/appliances are never bought now, so never promised either
        if can and (dp.get("no_big_goods") or {}).get("on") and (cat.get(sku) or (None,) * 5)[3] != "food" \
                and ((cat.get(sku) or (None,) * 5)[2] or 0) >= float((dp.get("no_big_goods") or {}).get("min_list", 30000)):
            can = False
        if not is_sad:
            cust[who][sku or word] = {"word": word, "sku": sku, "name": str(cat[sku][0])[:28] if sku else None, "t": int(t), "can": can}
        if can:
            e = skus.setdefault(sku, {"n": 0, "last": 0, "who": []})
            if who not in e["who"]:
                e["who"].append(who)
            e["n"], e["last"] = len(e["who"]), max(e["last"], int(t))
    # 12-03 21:40 owner ("응 그렇게 해줘"): a one-off item we do not normally carry (we sold it < 2 times in 72 h) that is not
    # food or lists over two_needed.list_max is bought only once 2+ different customers asked for it. 21:34: 18 such items
    # were bought one each in 8 h (cost ~281k) and 4 sold; sneakers 33,791, vitamins 22,612, a phone stand, a humidifier.
    # Those SKUs leave "skus" (nothing is bought) and go to "wait_two"; their askers are not promised (can False).
    tw = (params.get("promise") or {}).get("two_needed") or {}
    our_sold = Counter(sku_ for lst in bought.values() for ts_, sku_ in lst)
    wait_two = {}
    if tw.get("on"):
        for s_ in list(skus):
            v_ = cat.get(s_) or (None,) * 5
            if our_sold[s_] >= 2 or skus[s_]["n"] >= int(tw.get("min_askers", 2)):
                continue
            if v_[3] != "food" or (v_[2] or 0) > int(tw.get("list_max", 15000)):
                wait_two[s_] = skus.pop(s_)
        for w_, ps_ in cust.items():
            for p_ in ps_.values():
                if p_.get("sku") in wait_two:
                    p_["can"] = False
    out = {"built_at": int(now), "hours": HOURS,
           "customers": {w: sorted(v.values(), key=lambda p: -p["t"])[:4] for w, v in cust.items()},
           "skus": {s: {"n": e["n"], "last": e["last"], "name": str(cat[s][0])[:28]} for s, e in skus.items()},
           # customers whose last feeling about us is bad (sad_rows): for the handler's apology line + discount (agent task)
           "sad": {w: {"word": word, "sku": sku, "t": int(t)} for t, w, word, sku in sorted(sad)},
           "wait_two": {s: {"n": e["n"], "name": str(cat[s][0])[:28]} for s, e in wait_two.items()}}
    # 12-02 15:15: the apology line went out without the discount (the handler's cost lookup failed on a bad byte in
    # offers.jsonl) and nothing showed it, because the check waited for a real waiting customer. A probe customer who
    # always "waits" for a fresh grade A food unit with room over its cost lets ops/tasks.py promise_probe ask at any time.
    try:
        inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
        ok = [u for u in inv if u.get("kind") == "food" and str(u.get("grade") or "")[:1] == "A" and u.get("cost")
              and 0 < int(u.get("list_price") or 0) < 30000 and float(u.get("expires_at") or 0) > now + 48 * 3600]
        if ok:
            u = min(ok, key=lambda u: u["cost"] / u["list_price"])
            out["sad"][SAD_PROBE] = {"word": "지난 방문", "sku": None, "t": int(now) - 3600, "probe": True}
            out["customers"][PROBE] = [{"word": str(u.get("name") or "")[:14].strip(), "sku": u["sku"], "name": str(u.get("name") or "")[:28],
                                        "t": int(now) - 3600, "can": True, "probe": True}]
    except Exception:  # noqa: BLE001
        pass
    try:                                           # 12-03: the C clearance ladder (ops/clear_ladder.py) on the same cadence
        import clear_ladder
        msg = clear_ladder.step(cfg, now)
        if msg and not msg.startswith("waiting"):
            print("clear_ladder", msg, flush=True)
    except Exception as e:  # noqa: BLE001
        print("clear_ladder", e)
    try:                                           # 12-03: household hints ride on the promises build (same cadence)
        import persona_hint
        persona_hint.build(cfg, now)
    except Exception as e:  # noqa: BLE001
        print("persona_hint", e)
    q = cfg["dir"] / "state" / "promises.json"
    tmp = q.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(q)
    return out


if __name__ == "__main__":
    o = build(S.config())
    n_can = sum(1 for v in o["customers"].values() if any(p["can"] for p in v))
    print(f"waiting customers {len(o['customers'])} (item we can bring: {n_can}) · promised SKUs {len(o['skus'])}")
    for s, e in sorted(o["skus"].items(), key=lambda kv: -kv[1]["n"])[:20]:
        print(f"  {e['n']:3d} waiting · {e['name']}")
    cannot = Counter(p["word"] for v in o["customers"].values() for p in v if not p["can"])
    print("cannot bring (no such product, or the owner does not buy it):", cannot.most_common(14))
