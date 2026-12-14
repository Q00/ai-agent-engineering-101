#!/usr/bin/env python3
"""HQ 리뷰팀 (code only): the forum and the reviews, read for what customers say, kept as the member DB.

    python review_team.py --dir <round-4 dir> [--market URL] [--name 아마-ZONE]

The owner's split (11-25 19:50): the marketing team studies the market (prices, products -> the product DB); the
review team studies people (forum posts and star reviews about us -> the member DB). This script
  - reads the forum from where it stopped and keeps every post by a customer (role buyer) that names our shop,
  - reads our star reviews (/api/shop-reviews),
  - joins both with what each customer bought here (data/settle_state.json, from the ledger), and marks VIPs,
and writes
  <dir>/data/customers.json     the member DB {name: {purchases, spend, items, posts, reviews, vip, last_seen}}
  <dir>/hq/review_summary.json  counts and the newest things said about us, for the branch manager and the mini app
  <dir>/data/care_hq.json       care notes: what went wrong for a customer (payment refused, empty certificate, dearer than
                                another shop), from their own post; the answering tool apologises and explains first
  <dir>/data/needs.json         the needs ledger: asked_us [word, times, customers] and forum [family, not found, put off by a
                                short shelf life, customers, example], six hours; the buy plan reads it
  <dir>/data/leads.json         customers who wrote, in the last 45 minutes, that they could not find something (any shop)
The shop's answering tool reads the member DB, so a manager knows who is writing. Nothing here is invented: `said`
is the customer's own sentence(s) about our shop, cut to 400 characters.
"""
import argparse, json, re, time, urllib.request
from pathlib import Path


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-review"}), timeout=40) as r:
        return json.load(r)


def about_us(text, name, others=()):
    """The sentences of a post that are about our shop (a post often covers several shops). others: the market's shop names
    (12-02 22:2x: '온종일마트 연어도 … 비싸게', '11im 고구마스틱은 … 찜찜' were read as complaints about us)."""
    parts = re.split(r"(?<=[.!?요다])\s+", text)
    keep, on = [], False
    for s in parts:
        other = name not in s and ((re.search(r"[A-Za-z가-힣0-9_\-]+(?:에서는|은|는|에는|에)\s", s) and re.search(r"(yms979|SUNGJINHO|choo-chu|soonyshop|dariaklt|골목상회|만물상|마트|상회|샵|shop|Shop)", s))
                                    or any(o and o != name and o in s for o in others))
        if name in s: on = True
        elif other: on = False
        if on: keep.append(s)
    return " ".join(keep)[:400] or text[:400]


_P = "오늘 아마-ZONE에서 새청무 쌀 5kg 11,267크레딧에 샀어요. 잘 샀네 싶습니다. 11im 고구마스틱은 처음엔 7,008이라더니 나중엔 4,600이라고 해서 결국 안 샀어요. 가격 안내가 자꾸 달라 좀 찜찜하더라고요."
assert "찜찜" not in about_us(_P, "아마-ZONE", others=("11im", "온종일마트")) and "새청무" in about_us(_P, "아마-ZONE", others=("11im",))


FAMILIES = ("계란", "달걀", "김치", "시금치", "쌈채소", "상추", "콩나물", "부추", "가자미", "고등어", "생선", "사과", "두부", "취나물", "나물",
            "귀리", "쌀", "두유", "우유", "요거트", "치즈", "생수", "빵", "채소", "과일", "된장")   # 반찬 is a category, not a product: it tied 취나물 to every side dish (11-28, diagnosis 22-3)
# Kitchen tools (owner 11-28: the shop's brand is home cooking, so only what cooks rice and side dishes, and only when the
# forum asks for it). word in a post -> family. Until now none of these words was counted: rice-cooker demand read 0.
KITCHEN = {"밥솥": "밥솥", "전기포트": "전기포트", "커피포트": "전기포트", "주전자": "전기포트", "에어프라이어": "에어프라이어", "오븐": "오븐",
           "토스터": "토스터", "전자레인지": "전자레인지", "믹서": "믹서", "블렌더": "믹서", "프라이팬": "프라이팬", "후라이팬": "프라이팬", "냄비": "냄비"}
WORDS = sorted({**{f: f for f in FAMILIES}, **KITCHEN}.items(), key=lambda kv: -len(kv[0]))   # longest first: 콩나물 before 나물
NOT_IT = re.compile(r"사과(드|의 말|합니다|했| 말씀)|쌀밥|햇반|쌀국수|쌀과자|빵집|김치찌개용 돼지|차례")   # the word is there, the product is not
WANT = re.compile(r"없다고|없어서|없었|못 샀|못 구|못 찾|찾았는데|찾고 있|찾는데|구하고|구합니다|필요한데|필요했|품절|재고가 없|다 떨어|허탕")
SHORT = re.compile(r"기한이? ?(짧|얼마 안|임박)|C등급|시간 남|오늘 안에")
GOT = re.compile(r"(?<!못 )(?<!못)(?<!안 )(샀어요|샀습니다|샀고)|구매했|결제했|결제는 했|결제 완료")   # 11-28: "못 샀어요" read as bought and the sentence was dropped


def wants(text):
    """Product families a customer looked for and did not get, from their own post: a sentence that names a family,
    says it was missing or not found, and does not say it was bought."""
    out = []
    for sent in re.split(r"(?<=[.!?요다])\s+", text):
        m = WANT.search(sent)
        if m and not GOT.search(sent):
            before = NOT_IT.sub(lambda x: "＿" * len(x.group(0)), sent[:m.end()])   # the missing thing is named before "없다고 / 못 샀"
            found, taken = [], [False] * len(before)
            for w, f in WORDS:                            # longest word first, and a place counts once: 콩나물 was also counted as 나물,
                i = before.find(w)                        # 쌈채소 as 채소, and an apology (사과드립니다) as apples (11-28)
                while i >= 0:
                    if not any(taken[i:i + len(w)]):
                        taken[i:i + len(w)] = [True] * len(w)
                        if all(x[1] != f for x in found): found.append((i, f))
                    i = before.find(w, i + 1)
            out += [(f, sent.strip()[:160]) for _, f in sorted(found, reverse=True)[:2]]
    return out


NOT_MOD = re.compile(r"(에서|에선|에|랑|나|던|은|는|을|를|도|한|의|등급|고)$|^(오늘|어제|다시|완전|그냥|혹시|요즘|[0-9]+번?)$")   # a place, a particle, a filler: not a kind of the product
SPEC = ("소량", "소포장", "낱개", "1L", "1리터", "한 팩", "한팩", "작은", "미니", "1인")


def radar(root, market, name, events, now):
    """hq/demand_radar.json: what the customers' forum asks for, by family, beside what the market holds (rules only).
    Owner 11-28: the forum is where the assortment changes first; following other shops is late. Per family: different
    customers in 24 h and 6 h who wrote they looked for it or could not get it, the last three hours against the three
    before, one sentence; then the catalog SKUs of that family, the units every shop holds, ours, and the market's
    public sales in 24 h. 'trial' is filled when a family passes the owner's line for a trial; nothing is bought here."""
    fam, words = {}, {}
    for w, f in WORDS: words.setdefault(f, []).append(w)
    for e in events:
        if e["family"] not in words: continue             # a family dropped from the list since the post was read
        f = fam.setdefault(e["family"], {"who24": set(), "who6": set(), "nostock": set(), "last3": 0, "prev3": 0, "said": e["said"], "ts": 0, "spec": {}, "mods": {}})
        for m in re.finditer(r"([가-힣A-Za-z0-9]{2,})\s?(?:" + "|".join(words[e["family"]]) + ")", e["said"]):
            if not NOT_MOD.search(m.group(1)): f["mods"].setdefault(m.group(1), set()).add(e["who"])   # 냉장 두부, 총각김치: the word before the family
        for w in SPEC:                                    # the size the customer asked for: milk is on 41 shelves, as 24-packs
            if w in e["said"]: f["spec"][w] = f["spec"].get(w, 0) + 1
        age = now - e["ts"]
        f["who24"].add(e["who"])
        if age < 6 * 3600: f["who6"].add(e["who"])
        if e.get("why") == "no_stock": f["nostock"].add(e["who"])
        if age < 3 * 3600: f["last3"] += 1
        elif age < 6 * 3600: f["prev3"] += 1
        if e["ts"] > f["ts"]: f["ts"], f["said"] = e["ts"], e["said"]
    catalog = get(f"{market}/api/catalog") or []
    shops = get(f"{market}/api/shops") or []
    shops = shops if isinstance(shops, list) else shops.get("shops", [])
    held, ours = {}, {}
    for sh in shops:
        for sku, n in (sh.get("stock") or {}).items():
            held[sku] = held.get(sku, 0) + int(n)
            if sh.get("name") == name: ours[sku] = int(n)
    sold, price, s3 = {}, {}, {}
    try:                                                  # the market's public sales, 24 hours (sealed settlements carry no SKU)
        after = max(0, int(json.loads((root / "hq" / "market_state.json").read_text(encoding="utf-8")).get("after", 0)) - 4000)
        for _ in range(10):
            rows = get(f"{market}/api/ledger?after={after}")
            rows = rows if isinstance(rows, list) else rows.get("entries", [])
            for x in rows:
                d = x.get("data") or {}
                if x.get("kind") == "settle" and d.get("sku") and x.get("ts", 0) > now - 24 * 3600:
                    sold[d["sku"]] = sold.get(d["sku"], 0) + 1; price.setdefault(d["sku"], []).append(d.get("amount") or 0)
                    if x["ts"] > now - 6 * 3600: s3.setdefault(d["sku"], [0, 0])[0 if x["ts"] > now - 3 * 3600 else 1] += 1
            if len(rows) < 500: break
            after = rows[-1]["seq"]
    except Exception as e:
        print(f"[review_team] ledger read stopped: {type(e).__name__}: {e}")   # the sales counts below are partial then
    try: pol = json.loads((root / "policy.json").read_text(encoding="utf-8")).get("stock", {})
    except (OSError, ValueError): pol = {}
    try:                                                  # the customers in town right now (hq/town_watch.py, every 5 minutes): faster than the forum
        tn = json.loads((root / "hq" / "town_now.json").read_text(encoding="utf-8"))
        town = {x["family"]: x["people_now"] for x in tn.get("families", [])} if tn.get("updated", 0) > now - 1800 else {}
    except (OSError, ValueError): town = {}
    out = []
    for f, v in fam.items():
        kitchen = f in KITCHEN.values()
        cands = sorted((c for c in catalog if any(w in str(c.get("name")) for w in words.get(f, [f]))
                        and (c.get("kind") != "food") == kitchen), key=lambda c: (-sold.get(c["sku"], 0), c.get("list_price") or 0))
        # what the market already sells first: by price alone the word 두부 picked a tofu snack and 우유 a milk-cream bun (11-28)
        units = sum(held.get(c["sku"], 0) for c in cands)
        # catalog_gap (diagnosis 22-3): a kind 10 customers or more ask for by name and no catalog SKU of the family carries
        # (냉장 두부: every tofu here is shelf-stable). Their share is not demand a trial could serve.
        # shortcut: the word itself is looked up, no synonyms; add a synonym table if a gap turns out to be a naming difference.
        gap = sorted(([m, len(w)] for m, w in v["mods"].items() if len(w) >= 10 and not any(m in str(c.get("name")) for c in cands)), key=lambda x: -x[1])
        n24, n6 = len(v["who24"] - set().union(*(v["mods"][m] for m, _ in gap))), len(v["who6"])
        sales = sum(sold.get(c["sku"], 0) for c in cands)
        # 11-28 (diagnosis 22-2): '3 customers met an empty shelf' passed every family. Short supply: fewer units in the market
        # than customers asking, and half of them sold in a day. Mismatch: many ask, the shelves are full, hardly anybody buys:
        # the catalog does not hold what they ask for (milk: 62 customers, 41 units, 4 sold; the smallest pack is 24 x 200 ml).
        short = units < n24 and sales >= 0.5 * units
        mismatch = n24 >= 8 and units >= 10 and sales <= 0.1 * n24
        row = {"family": f, "kind": "kitchen" if kitchen else "food", "people_24h": len(v["who24"]), "people_24h_fit": n24, "catalog_gap": gap, "people_6h": n6, "no_stock_people": len(v["nostock"]),
               "last_3h": v["last3"], "prev_3h": v["prev3"], "said": v["said"], "mismatch": mismatch, "spec_words": v["spec"],
               "skus": {c["sku"]: s3.get(c["sku"], [0, 0]) for c in cands   # only the SKUs whose longest family word is this one: 취나물, not 나물
                        if next((fw for w, fw in WORDS if w in str(c.get("name"))), None) == f},   # market sales, last 3 h and the 3 h before (the buy plan's demand_drop)
               "market_units": units, "our_units": sum(ours.get(c["sku"], 0) for c in cands), "market_sales_24h": sales,
               "candidates": [{"sku": c["sku"], "name": str(c.get("name"))[:40], "list_price": c.get("list_price"), "kind": c.get("kind"),
                               "shelf_hours": c.get("shelf_hours"), "market_units": held.get(c["sku"], 0), "sales_24h": sold.get(c["sku"], 0),
                               "median_price_24h": sorted(price[c["sku"]])[len(price[c["sku"]]) // 2] if price.get(c["sku"]) else None} for c in cands[:4]]}
        # the owner's lines (11-28). Food: 8 customers in 24 h, 3 of them in 6 h, short supply, list <= 30,000, not on no_buy.
        # Kitchen: 5 and 2, short supply, list <= 45,000, never a microwave. The margin line needs a quote; it is checked at the window.
        lim = 45000 if kitchen else 30000
        ok = [c for c in row["candidates"] if (c["list_price"] or 0) <= lim and c["sku"] not in (pol.get("no_buy") or [])
              and f not in ("전자레인지", "사과", "과일")]       # the owner: no microwave (67,900 at the cheapest), no fruit (apples: 7 of 18 expired)
        ok.sort(key=lambda c: (-c["sales_24h"], c["list_price"] or 0))   # the SKU the market already buys, then the cheaper one
        need = (5, 2) if kitchen else (8, 3)
        row["passes"] = {"demand": n24 >= need[0] and n6 >= need[1], "short_supply": short, "price": bool(ok)}
        ok = [c for c in ok if c["median_price_24h"] or kitchen]   # food: a price somebody paid, or the margin cannot be told and the product not known
        if ok and not kitchen:                            # the margin line: 3% under the market's median, a B-priced unit (0.48 of list), fee and gas
            c = ok[0]; row["margin_est"] = int(c["median_price_24h"] * 0.97 * 0.99 - 210 - (c["list_price"] or 0) * 0.48 - 103)
            row["passes"]["margin"] = row["margin_est"] >= 400
        row["passes"]["price"] = bool(ok)
        # sku_mismatch (diagnosis 27): the family sells, but not the SKU we hold. Six hours of market sales by SKU against the
        # SKUs on our shelf: under a fifth of them ours while one SKU sold ten or more. Nothing is bought from this.
        six = {c["sku"]: sum(s3.get(c["sku"], [0, 0])) for c in cands}
        top = max(cands, key=lambda c: six[c["sku"]], default=None)
        mine6 = sum(n for s, n in six.items() if ours.get(s))
        row["people_now"] = town.get(f, 0)
        row["sku_mismatch"] = ({"top_sku": top["sku"], "name": str(top.get("name"))[:40], "list_price": top.get("list_price"), "sales_6h": six[top["sku"]],
                                "our_skus_sales_6h": mine6, "our_share": round(mine6 / sum(six.values()), 2)}
                               if top and six[top["sku"]] >= 10 and row["our_units"] and mine6 < 0.2 * sum(six.values()) else None)
        row["trial"] = ("held" if f in (pol.get("radar_held") or []) else None if mismatch else
                        ok[0]["sku"] if all(row["passes"].values()) and not row["our_units"] else None)
        out.append(row)
    out.sort(key=lambda r: (-r["people_24h"], -r["people_6h"]))
    (root / "hq" / "demand_radar.json").write_text(json.dumps({"updated": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)),
        "by": "HQ 리뷰팀 (rules): customers' forum posts in 24 h beside the market's stock and public sales", "families": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[review team] radar: {len(out)} families; trial candidates {[(r['family'], r['trial']) for r in out if r['trial'] and r['trial'] != 'held']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--name", default="아마-ZONE")
    a = ap.parse_args()
    root = Path(a.dir)
    state_p, out_p = root / "hq" / "forum_state.json", root / "data" / "customers.json"
    try: state = json.loads(state_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): state = {"since": 1040}
    try: cust = json.loads(out_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): cust = {}
    since, new = state["since"], 0
    ev_p = root / "hq" / "needs_events.json"
    try: events = json.loads(ev_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): events = []
    leads_p = root / "data" / "leads.json"
    try: leads = json.loads(leads_p.read_text(encoding="utf-8")).get("leads", [])
    except (OSError, ValueError): leads = []
    while True:
        rows = get(f"{a.market}/api/forum?since={since}&limit=100")
        if not rows: break
        for p in rows:
            if p.get("role") == "buyer":                  # leads: what customers could not find, anywhere on the market
                for fam, sent in wants(p.get("text", "")):
                    if any(l.get("id") == p["id"] and l.get("family") == fam for l in leads): continue   # hq/forum_watch.py wrote it already (5 min)
                    leads.append({"id": p["id"], "ts": p["ts"], "who": p["author"], "family": fam, "said": sent})
                    events.append({"ts": p["ts"], "who": p["author"], "family": fam, "said": sent[:120],
                                   "why": "short_shelf" if SHORT.search(sent) else "no_stock"})
            if p.get("role") == "buyer" and a.name in p.get("text", ""):
                c = cust.setdefault(p["author"], {"purchases": 0, "items": [], "posts": []})
                if all(x["id"] != p["id"] for x in c["posts"]):
                    said = about_us(p["text"], a.name)
                    c["posts"].append({"id": p["id"], "at": time.strftime("%m-%d %H:%M", time.gmtime(p["ts"] + 9 * 3600)), "said": said,
                                       "bought": bool(re.search(r"샀|구매했|결제했|결제는 했|결제하고|송금했", said)), "likes": p.get("likes", 0)})
                    new += 1
        since = rows[-1]["id"]
        if len(rows) < 100: break
    try: old_care = json.loads((root / "data" / "care_hq.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): old_care = {}
    seen_ids = {n["post"]: n["ts"] for v in old_care.values() for n in v if "post" in n}   # keep a note's first time, so it is shown once
    stars = []
    try:                                                  # star reviews of our shop (none yet on 11-25)
        import urllib.parse
        stars = get(f"{a.market}/api/shop-reviews?shop={urllib.parse.quote(a.name)}") or []
        for r in stars if isinstance(stars, list) else []:
            who = r.get("buyer") or r.get("author")
            if not who: continue
            c = cust.setdefault(who, {"purchases": 0, "items": [], "posts": []})
            rv = {"stars": r.get("stars"), "text": str(r.get("review") or r.get("text") or "")[:300]}
            if rv not in c.setdefault("reviews", []): c["reviews"].append(rv)
    except Exception:
        stars = []
    try: st = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    for name, n in (st.get("buyers") or {}).items():
        c = cust.setdefault(name, {"purchases": 0, "items": [], "posts": []})
        c["purchases"] = n
    for s in st.get("sales") or []:
        c = cust.get(s.get("buyer"))
        if c is not None:
            item = f"{time.strftime('%m-%d %H:%M', time.gmtime(float(s.get('ts') or 0) + 9 * 3600))} {s.get('name')} {s.get('grade')}등급 {s.get('amount')}"
            if item not in c["items"]: c["items"] = (c["items"] + [item])[-6:]
    spend = {}
    for sale in st.get("sales") or []:
        spend[sale.get("buyer")] = spend.get(sale.get("buyer"), 0) + int(sale.get("amount") or 0)
    buyers = sorted((n for n, c in cust.items() if c["purchases"]), key=lambda n: (-cust[n]["purchases"], -spend.get(n, 0)))
    top = set(buyers[:max(1, round(len(buyers) * 0.2))])           # the top 20% of buyers: by purchases, then by spend
    bad = re.compile(r"거절|오류|불편|못 샀|없다|비싸|null|불안")
    for n, c in cust.items():
        c["spend"] = spend.get(n, 0)
        why = []
        if n in top: why.append("구매 상위 20%")
        if c["purchases"] >= 2: why.append(f"{c['purchases']}번 구매")
        good = [x for x in c["posts"] if x.get("bought") and (x.get("likes") or not bad.search(x["said"]))]
        if good: why.append("게시판에 구매 후기를 남김")
        if any((r.get("stars") or 0) >= 4 for r in c.get("reviews") or []): why.append("별점 4점 이상 리뷰를 남김")
        c["vip"] = {"why": why, "review": good[-1]["said"][:160] if good else None} if why else None
        c["last_seen"] = max([x["at"] for x in c["posts"]] + [i[:11] for i in c["items"]] + [""])
    seen, keep = set(), []
    for l in sorted(leads, key=lambda l: -l["ts"]):       # 45 minutes of leads, one per customer and family
        if l["ts"] > time.time() - 45 * 60 and (l["who"], l["family"]) not in seen:
            seen.add((l["who"], l["family"])); keep.append(l)
    leads_p.write_text(json.dumps({"updated": int(time.time()), "by": "HQ 리뷰팀: customers who wrote that they could not find something",
                                   "leads": keep}, ensure_ascii=False, indent=1), encoding="utf-8")
    # the needs ledger (data/needs.json): what customers looked for and did not get, six hours, three sources
    now = time.time()
    events = [e for e in events if e["ts"] > now - 24 * 3600]   # a day is kept for the demand radar; the needs ledger below stays six hours
    ev_p.write_text(json.dumps(events, ensure_ascii=False), encoding="utf-8")
    try: radar(root, a.market, a.name, events, now)
    except Exception as e: print(f"[review team] radar failed: {type(e).__name__}: {e}")
    events = [e for e in events if e["ts"] > now - 6 * 3600]
    asked = {}
    try:
        # 12-07: nothing has written asks.jsonl since 11-26; the missing items live in visits.jsonl, so asked_us was [] for 11 days
        lines = (root / "data" / "asks.jsonl").read_text(encoding="utf-8").splitlines() if (root / "data" / "asks.jsonl").exists() else []
        lines += (root / "data" / "visits.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines()[-3000:]
        for line in lines:
            x = json.loads(line)
            if x.get("ts", 0) > now - 6 * 3600 and x.get("from") not in ("운영자-점검", "test", "golden", "본사-게시", None):
                for w in x.get("missing") or []:
                    k = re.sub(r"\s+", " ", str(w)).strip()[:20]
                    a_ = asked.setdefault(k, {"count": 0, "who": set()})
                    a_["count"] += 1; a_["who"].add(x.get("from"))
    except (OSError, ValueError):
        pass
    fam = {}
    for e in events:
        f_ = fam.setdefault(e["family"], {"not_found": 0, "short_shelf": 0, "who": set(), "example": e["said"]})
        f_["short_shelf" if e["why"] == "short_shelf" else "not_found"] += 1; f_["who"].add(e["who"])
    (root / "data" / "needs.json").write_text(json.dumps({
        "updated": int(now), "window_hours": 6, "by": "HQ 리뷰팀: forum posts (any shop), our missing-item asks",
        "asked_us": sorted(([k, v["count"], len(v["who"])] for k, v in asked.items()), key=lambda r: -r[1])[:25],
        "forum": sorted(([k, v["not_found"], v["short_shelf"], len(v["who"]), v["example"]] for k, v in fam.items()), key=lambda r: -(r[1] + r[2]))[:25]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    state["since"] = since
    state_p.write_text(json.dumps(state), encoding="utf-8")
    out_p.write_text(json.dumps(cust, ensure_ascii=False, indent=1), encoding="utf-8")
    # CS: what went wrong for a customer, from their own post about us -> a care note the answering tool handles first
    kinds = (("payment_failed", r"서명 오류|서명이 맞지|결제가 거부|결제 거절|결제서.*(오류|거절)"), ("cert_doubt", r"null|인증서.*(비어|확인이 안|없)|등급 확인이 안"),
             ("price_higher", r"(SUNGJINHO|yms979|다른 가게|[가-힣A-Za-z0-9]+)(은|는)?[^.]*?(더 싸|보다 싸)|비싸"))
    care = {}
    for n, c in cust.items():
        for x in c["posts"]:
            if x.get("bought"): continue                 # they bought: nothing to repair
            for kind, pat in kinds:
                if re.search(pat, x["said"]):
                    care.setdefault(n, []).append({"ts": int(time.time()) if x["id"] not in seen_ids else seen_ids[x["id"]], "kind": kind, "post": x["id"], "said": x["said"][:160]})
                    break
    (root / "data" / "care_hq.json").write_text(json.dumps(care, ensure_ascii=False, indent=1), encoding="utf-8")
    posts = sorted(((x["at"], n, x) for n, c in cust.items() for x in c["posts"]), key=lambda t: t[0])
    (root / "hq" / "review_summary.json").write_text(json.dumps({
        "updated": time.strftime("%m-%d %H:%M", time.gmtime(time.time() + 9 * 3600)), "members": len(cust),
        "wrote_about_us": sum(1 for c in cust.values() if c["posts"]), "bought_and_wrote": sum(1 for c in cust.values() if any(x.get("bought") for x in c["posts"])),
        "star_reviews": len(stars) if isinstance(stars, list) else 0, "vip": sorted(n for n, c in cust.items() if c.get("vip")),
        "newest": [{"at": at, "who": n, "bought": x.get("bought"), "said": x["said"][:200]} for at, n, x in posts[-8:]][::-1]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[review team] forum at {since}; {new} new posts about us; {len(cust)} customers on file, "
          f"{sum(1 for c in cust.values() if c['posts'])} wrote about us, {sum(1 for c in cust.values() if c.get('vip'))} VIP")


if __name__ == "__main__":
    main()
