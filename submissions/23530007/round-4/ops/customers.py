#!/usr/bin/env python3
"""Customer personas: one profile per village household, kept in our market DB (user 11-26 17:30 KST).

    .venv/bin/python ops/customers.py --build        rebuild every profile now (watch: every 30 minutes)
    .venv/bin/python ops/customers.py <name>          print one profile (e.g. 최영인-0b17)
    .venv/bin/python ops/customers.py --top 20        the customers who buy most, one line each
    .venv/bin/python ops/customers.py --segments      how many customers fall in each segment

Sources, all public or our own: the market ledger (every purchase at every shop, orders), /api/village (where each
customer lives and who is in town, logged every 10 minutes into customer_presence), our request log (what they said to
us), our offer log (what we offered them, which price arm), our refunds, and the customers' forum posts. The market
publishes no profile text for customers (their cards are empty), so household hints (alone, children, parents, guests)
come from their own words to us and on the forum.

Tables in state_dir/market.db:
  customer_profile          name (key) -> the current profile (columns below + JSON fields), rebuilt in place
  customer_profile_history  one row per customer per KST day: the profile as it was that day (kept, never rewritten)
  customer_presence         ts, name, lives_in: who was in town at each village snapshot
"""
import argparse
import json
import re
import statistics as st
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

KST = 9 * 3600
HINTS = {"혼자 삶": r"혼자|자취|1인", "아이 있음": r"아이|애들|아들|딸|손주|유치원|학교", "부모님과": r"부모님|어머니|아버지|시어머니|장모",
         "부부": r"남편|아내|집사람|와이프", "손님 접대": r"손님(이|들)? ?(오|온|와)|손님상|집들이|생일|제사|명절",
         "건강 신경": r"건강|다이어트|저염|당뇨|혈압", "아침 식사": r"아침|출근 전", "도시락": r"도시락|점심"}
BOUGHT = r"샀어|샀습|샀고|구매했|결제했|결제됐|결제가 됐|결제를 마쳤"
LOOKED = r"사지 않았|사지는 않|안 샀|구매하지 않|구매는 하지 않|결제하지 않|결제는 하지 않|주문하진 않|주문하지 않|확인만 했|둘러만|보기만 했"
COMPLAIN = r"못 ?받|거절|실패|불만|짧|부족|오류|안 ?돼|안 ?됐|비싸|속았|틀렸|달랐|문제|불친절|환불"
PRAISE = r"만족|좋았|좋아요|추천|친절|저렴|싸게|잘 ?샀|믿을|빠르|정확|정직|괜찮|감사"
WORDS = ("계란", "두부", "김치", "쌀", "우유", "라면", "생수", "커피", "사과", "콩나물", "시금치", "고등어", "가자미", "취나물",
         "휴지", "세제", "크리넥스", "바나나", "빵", "요거트", "두유", "감귤", "고기", "과자", "차")

SCHEMA = """
create table if not exists customer_profile(name text primary key, updated int, lives_in text, first_buy int, last_buy int,
  purchases int, spend int, median_paid int, price_to_list real, our_purchases int, our_share real, main_shop text,
  main_shop_share real, same_shop_next real, interval_h real, segment text, summary text, data text);
create table if not exists customer_profile_history(day text, name text, ts int, data text, primary key(day, name));
create table if not exists customer_presence(ts int, name text, lives_in text, primary key(ts, name));
"""


def connect(cfg):
    db = market_db.connect(cfg)
    db.executescript(SCHEMA)
    return db


def log_presence(cfg):
    """Who is in town now and where they live (the village API shows it; the stored village rows keep only a count)."""
    _, v, _ = S.fetch(f"{cfg['market']}/api/village", timeout=20)
    if not isinstance(v, dict) or not isinstance(v.get("in_town"), list):
        return 0
    now = int(time.time())
    db = connect(cfg)
    try:
        rows = [(now, x.get("name"), x.get("lives_in")) for x in v["in_town"] if isinstance(x, dict) and x.get("name")]
        db.executemany("insert or ignore into customer_presence values(?,?,?)", rows)
        db.commit()
        return len(rows)
    finally:
        db.close()


def build(cfg, now=None):
    now = now or time.time()
    market_db.update(cfg)
    log_presence(cfg)
    db = connect(cfg)
    try:
        cat = {r["sku"]: (r["name"], r["leaf"], r["list_price"] or 0) for r in db.execute("select sku, name, leaf, list_price from catalog")}
        url2name = {}
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("url"):
                url2name[S.norm_url(d["url"])] = d.get("name")
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        buys = defaultdict(list)
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 order by seq"):
            d = json.loads(r["data"] or "null") or {}
            u = S.norm_url(d.get("shop"))
            buys[d.get("buyer")].append({"t": r["ts"], "shop": cfg["name"] if u in mine else url2name.get(u), "sku": d.get("sku"),
                                         "paid": int(d.get("amount") or 0), "grade": d.get("grade"), "sealed": bool(d.get("sealed"))})
        orders = Counter(json.loads(r["data"] or "null").get("buyer") for r in db.execute("select data from ledger where kind='order' and round>=4"))
        home = {}
        seen_town = Counter()
        for r in db.execute("select name, lives_in from customer_presence"):
            home[r["name"]] = r["lives_in"]
            seen_town[r["name"]] += 1
        said = defaultdict(list)
        for x in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl"):
            if x.get("who"):
                said[x["who"]].append(x)
        offered = defaultdict(list)
        for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl"):
            if o.get("who"):
                offered[o["who"]].append(o)
        # a refund line has the wallet and the paying transaction, not the name: find the customer by that transaction
        tx2buyer = {}
        for r in db.execute("select data from ledger where kind='settle' and round>=4"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("tx_hash"):
                tx2buyer[d["tx_hash"].lower()] = d.get("buyer")
        refunds = Counter()
        for x in market_db.jsonl(cfg["dir"] / "state" / "refunds.jsonl"):
            who = x.get("who") or tx2buyer.get(str(x.get("ref_tx") or "").lower())
            if who:
                refunds[who] += 1
        posts = defaultdict(list)
        for p in market_db.jsonl(cfg["state_dir"] / "forum_r4.jsonl"):
            if p.get("role") == "buyer":
                posts[p.get("author")].append(p)
        shop_names = sorted({r["name"] for r in db.execute("select distinct name from shops")}, key=len, reverse=True)
        names = set(buys) | set(said) | set(home) | set(posts)
        names = {n for n in names if n and re.search(r"-[0-9a-f]{4}$", str(n))}      # village households only
        day = time.strftime("%Y-%m-%d", time.gmtime(now + KST))
        out = 0
        for n in names:
            b = sorted(buys.get(n, []), key=lambda x: x["t"])
            paid = [x["paid"] for x in b if x["paid"]]
            lst = sum(cat.get(x["sku"], ("", "", 0))[2] for x in b if x["paid"])
            shops = Counter(x["shop"] for x in b)
            ours = shops.get(cfg["name"], 0)
            nxt = [b[i]["shop"] == b[i + 1]["shop"] for i in range(len(b) - 1)]
            gaps = [(b[i + 1]["t"] - b[i]["t"]) / 3600 for i in range(len(b) - 1)]
            cats = Counter(cat.get(x["sku"], ("", "?"))[1] for x in b)
            skus = Counter(cat.get(x["sku"], (x["sku"],))[0][:30] for x in b)
            hours = Counter(time.gmtime(x["t"] + KST).tm_hour for x in b)
            grades = Counter(x["grade"] for x in b if x["grade"])
            texts = " ".join(str(x.get("text") or "") for x in said.get(n, [])) + " " + " ".join(p.get("text") or "" for p in posts.get(n, []))
            asked = Counter(w for x in said.get(n, []) for w in WORDS if w in str(x.get("text") or ""))
            bought_words = Counter(w for x in b for w in WORDS if w in cat.get(x["sku"], ("",))[0])
            unmet = [w for w, c in asked.most_common() if not bought_words.get(w)]
            offs = offered.get(n, [])
            our_units = {x.get("unit") for x in offs}
            arms = Counter(o.get("arm") for o in offs)
            plain = re.sub(r"\[[^\]]*\]|[가-힣A-Za-z0-9]*(무항생제|유기농|무농약|유정란|난각번호)[가-힣A-Za-z0-9]*", " ", texts)
            hints = [k for k, rx in HINTS.items() if re.search(rx, plain)]
            fp = posts.get(n, [])
            comp = sum(1 for p in fp if re.search(COMPLAIN, p.get("text") or ""))
            prai = sum(1 for p in fp if re.search(PRAISE, p.get("text") or ""))
            about_us = [p.get("text", "")[:160] for p in fp if cfg["name"] in (p.get("text") or "")][-3:]
            ptl = round(sum(paid) / lst, 3) if lst else None
            main, mcount = (shops.most_common(1)[0] if shops else (None, 0))
            seg = []
            if ours >= 3 and ours / max(len(b), 1) >= 0.5:
                seg.append("우리 단골")
            elif ours >= 1:
                seg.append("우리 손님")
            elif b:
                seg.append("다른 가게 손님")
            else:
                seg.append("아직 구매 없음")
            if len(b) >= 8:
                seg.append("자주 삼")
            if ptl is not None and ptl < 0.62:
                seg.append("싼 것 찾음")
            elif ptl is not None and ptl >= 0.8:
                seg.append("값 덜 따짐")
            if grades and grades.get("A", 0) / sum(grades.values()) >= 0.5:
                seg.append("A등급 선호")
            if grades and grades.get("C", 0) / sum(grades.values()) >= 0.3:
                seg.append("C등급도 삼")
            if nxt and sum(nxt) / len(nxt) < 0.25:
                seg.append("가게 자주 바꿈")
            if fp and comp >= 2 and comp / len(fp) >= 0.3:       # most customers post ~10 times; a third or more complaining
                seg.append("불만 많음")
            if unmet:
                seg.append("찾는데 못 산 것 있음")
            top_hour = hours.most_common(1)[0][0] if hours else None
            summary = " · ".join(x for x in [
                home.get(n) or "동네 모름",
                f"{len(b)}번 구매(우리 {ours})" if b else "구매 없음",
                ", ".join(c for c, _ in cats.most_common(3) if c and c != "?") or None,
                (f"정가의 {ptl:.0%}에 삼" if ptl else None),
                (f"주로 {top_hour}시" if top_hour is not None else None),
                (", ".join(hints) if hints else None),
                (f"우리에게 찾은 것: {', '.join(unmet[:3])}" if unmet else None)] if x)
            data = {"categories": dict(cats.most_common(8)), "items": dict(skus.most_common(8)), "grades": dict(grades),
                    "hours_kst": dict(sorted(hours.items())), "shops": dict(shops.most_common(8)), "orders": orders.get(n, 0),
                    "messages_to_us": len(said.get(n, [])), "asked_us": dict(asked.most_common(8)), "unmet_asks": unmet[:8],
                    "offers_from_us": len(offs), "offer_arms": {str(k): v for k, v in arms.items()},
                    "bought_from_our_offers": sum(1 for x in b if x["shop"] == cfg["name"]), "refunds": refunds.get(n, 0),
                    "forum_posts": len(fp), "forum_complaints": comp, "forum_praise": prai, "forum_about_us": about_us,
                    "household_hints": hints, "times_in_town": seen_town.get(n, 0), "spent_by_shop": {}}
            for x in b:
                data["spent_by_shop"][x["shop"]] = data["spent_by_shop"].get(x["shop"], 0) + x["paid"]
            # user 11-26: customers who looked and did not buy (their own forum words, or our offer with no purchase from
            # us after it) in the last 24 h: the handler offers them a little less if they come back
            look = None
            last_ours_t = max((x["t"] for x in b if x["shop"] == cfg["name"]), default=0)
            for p_ in sorted(fp, key=lambda p_: -(p_.get("ts") or 0)):
                if (p_.get("ts") or 0) < now - 86400:
                    break
                tx = p_.get("text") or ""
                if re.search(LOOKED, tx) and not re.search(BOUGHT, tx) and (p_.get("ts") or 0) > last_ours_t:
                    shop = next((sh for sh in shop_names if sh in tx), None)
                    look = {"at": int(p_["ts"]), "source": "forum", "where": shop, "said": tx[:160]}
                    break
            if not look and offs:
                o_last = max(offs, key=lambda o: o.get("t", 0))
                if o_last.get("t", 0) >= now - 86400 and o_last.get("t", 0) > last_ours_t + 60:
                    look = {"at": int(o_last["t"]), "source": "our offer", "where": cfg["name"],
                            "item": cat.get(o_last.get("sku"), (o_last.get("sku"),))[0][:40], "price": o_last.get("price")}
            data["looked_no_buy"] = look
            lastours = next((x for x in reversed(b) if x["shop"] == cfg["name"]), None)
            data["last_from_us"] = {"item": cat.get(lastours["sku"], (lastours["sku"],))[0][:40], "t": int(lastours["t"]),
                                    "grade": lastours["grade"]} if lastours else None
            row = (n, int(now), home.get(n), int(b[0]["t"]) if b else None, int(b[-1]["t"]) if b else None, len(b), sum(paid),
                   int(st.median(paid)) if paid else None, ptl, ours, round(ours / len(b), 3) if b else None, main,
                   round(mcount / len(b), 3) if b else None, round(sum(nxt) / len(nxt), 3) if nxt else None,
                   round(st.median(gaps), 1) if gaps else None, ",".join(seg), summary, json.dumps(data, ensure_ascii=False))
            db.execute("insert or replace into customer_profile values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
            db.execute("insert or replace into customer_profile_history values(?,?,?,?)",
                       (day, n, int(now), json.dumps(dict(zip(("name", "updated", "lives_in", "first_buy", "last_buy", "purchases", "spend",
                                                                   "median_paid", "price_to_list", "our_purchases", "our_share", "main_shop",
                                                                   "main_shop_share", "same_shop_next", "interval_h", "segment", "summary"), row[:17]),
                                                          data=data), ensure_ascii=False)))
            out += 1
        db.commit()
        export(cfg, db)
        return out
    finally:
        db.close()


def export(cfg, db):
    """state/personas.json for the shop's own handler (user 11-26: answer each customer by its persona). Short facts
    per household: what it usually buys from us and anywhere, the grade it likes, how price-minded it is, what it asked
    us for and could not get (and whether we hold it now), household hints, and whether it often complains. Prices stay
    the same for everyone; only what is offered first and what is said changes."""
    _, sh, _ = S.fetch(f"{cfg['market']}/api/shops", timeout=20)
    held = next((x.get("stock") or {} for x in (sh or {}).get("shops", []) if x.get("name") == cfg["name"]), {}) if isinstance(sh, dict) else {}
    names = {r["sku"]: r["name"] for r in db.execute("select sku, name from catalog")}
    # 11-26 23:50 (user: "#280 그 데이터로 진행"): each villager's own persona (ops/nemotron_match.py, table
    # customer_persona) and what households like it buy. pack: small first for 1-2 person and 60+ households, large
    # first for families with children (market-wide 11-24..26: 86% of 24-pack milk and 53% of 40-egg trays went to
    # families with children; 57% of '소포장' items to buyers 60+). suggest: SKUs most bought by the same household
    # type and age band that this customer has not bought yet.
    pers = {}
    try:
        pers = {r["name"]: dict(r) for r in db.execute("select * from customer_persona")}
    except Exception:  # noqa: BLE001
        pass

    def house(pp):
        f = pp.get("family_type") or ""
        return ("1인" if f == "혼자 거주" else "2인" if f == "배우자와 거주" else "자녀가족" if "자녀" in f and "배우자" in f
                else "한부모" if "한부모" in f else "부모와 동거")

    def band(a):
        return "20-30대" if (a or 0) < 40 else "40-50대" if (a or 0) < 60 else "60대+"
    peer = {}
    try:
        for r in db.execute("select data from ledger where kind='settle' and round>=4"):
            d = json.loads(r["data"] or "null") or {}
            pp = pers.get(d.get("buyer"))
            if pp and d.get("sku"):
                k = (house(pp), band(pp.get("age")))
                peer.setdefault(k, {})
                peer[k][d["sku"]] = peer[k].get(d["sku"], 0) + 1
    except Exception:  # noqa: BLE001
        pass
    # 11-27 (user): how much shelf life each customer needs left to buy a perishable, from its own purchases anywhere
    # (fraction of the SKU's shelf hours left at the sale). Market-wide: median .64, 10th percentile .37; short-dated
    # sales went at .44 of list vs .68. fresh: "picky" (never under .5), "normal" (.35-.5), "loose" (.2-.35),
    # "any" (under .2 seen); fewer than 5 perishable buys -> no fresh key (treat as normal).
    shelf = {r["sku"]: r["shelf_hours"] for r in db.execute("select sku, shelf_hours from catalog")}
    fresh_seen = {}
    try:
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4"):
            d = json.loads(r["data"] or "null") or {}
            h = shelf.get(d.get("sku"))
            if d.get("buyer") and d.get("expires_at") and h and h < 700:
                fresh_seen.setdefault(d["buyer"], []).append((d["expires_at"] - r["ts"]) / 3600 / h)
    except Exception:  # noqa: BLE001
        pass
    needs_due = (S.read_json(cfg["dir"] / "state" / "needs.json", {}) or {}).get("due") or {}
    out = {}
    for r in db.execute("select * from customer_profile"):
        d = json.loads(r["data"] or "{}")
        g = d.get("grades") or {}
        tot = sum(g.values()) or 1
        unmet = d.get("unmet_asks") or []
        now_held = [w for w in unmet if any(w in (names.get(k) or "") and v > 0 for k, v in held.items())]
        out[r["name"]] = {"segment": r["segment"], "lives_in": r["lives_in"], "buys": r["purchases"], "ours": r["our_purchases"],
                          "usual": list((d.get("items") or {}).keys())[:3], "categories": list((d.get("categories") or {}).keys())[:3],
                          "grade_pref": "A" if g.get("A", 0) / tot >= 0.5 else ("C ok" if g.get("C", 0) / tot >= 0.3 else "B"),
                          "price": "cheap" if (r["price_to_list"] or 1) < 0.62 else ("not price-minded" if (r["price_to_list"] or 0) >= 0.8 else "normal"),
                          "asked_unmet": unmet[:4], "unmet_now_in_stock": now_held, "household": d.get("household_hints") or [],
                          "complains_often": "불만 많음" in (r["segment"] or ""), "refunded": d.get("refunds", 0),
                          "last_buy_from_us": d.get("last_from_us"), "looked_no_buy": d.get("looked_no_buy")}
        fs = sorted(fresh_seen.get(r["name"]) or [])
        if len(fs) >= 5:
            m = fs[0]
            out[r["name"]]["fresh"] = "picky" if m >= 0.5 else "normal" if m >= 0.35 else "loose" if m >= 0.2 else "any"
            out[r["name"]]["fresh_min"] = round(m, 2)
            out[r["name"]]["fresh_p10"] = round(fs[int(0.1 * (len(fs) - 1))], 2)
        pp = pers.get(r["name"])
        if pp:
            h, b = house(pp), band(pp.get("age"))
            cook = (pp.get("culinary") or "").split(".")[0][:90]
            out[r["name"]]["who"] = {"sex": pp.get("sex"), "age": pp.get("age"), "household": h, "job": pp.get("occupation"),
                                     "housing": pp.get("housing"), "cooks": cook}
            out[r["name"]]["pack"] = "large" if h == "자녀가족" else ("small" if h in ("1인", "2인") or b == "60대+" else "normal")
            mine_items = set((d.get("items") or {}).keys())
            ranked = sorted((peer.get((h, b)) or {}).items(), key=lambda kv: -kv[1])
            due = [sk for sk in (needs_due.get(r["name"]) or []) if held.get(sk)]   # ops/needs.py: about to run out
            peers = [sk for sk, _ in ranked if (names.get(sk) or "") not in mine_items and held.get(sk) and sk not in due]
            out[r["name"]]["suggest"] = (due + peers)[:3]
            out[r["name"]]["due"] = due[:3]
    try:                                                   # the same thresholds kept in the persona DB (user 11-27)
        db.execute("create table if not exists customer_fresh(name text primary key, fresh text, fresh_min real,"
                   " fresh_p10 real, n integer, updated integer)")
        db.executemany("insert or replace into customer_fresh values(?,?,?,?,?,?)",
                       [(k, v["fresh"], v["fresh_min"], v["fresh_p10"], len(fresh_seen.get(k) or []), int(time.time()))
                        for k, v in out.items() if v.get("fresh")])
        db.commit()
    except Exception:  # noqa: BLE001
        pass
    p = cfg["dir"] / "state" / "personas.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"built_at": int(time.time()), "customers": out}, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)


def show(cfg, name):
    db = connect(cfg)
    try:
        r = db.execute("select * from customer_profile where name=?", (name,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["data"] = json.loads(d["data"])
        d["history_days"] = [x[0] for x in db.execute("select day from customer_profile_history where name=? order by day", (name,))]
        return d
    finally:
        db.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--top", type=int)
    ap.add_argument("--segments", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    if a.build:
        print("profiles", build(cfg))
    if a.name:
        print(json.dumps(show(cfg, a.name), ensure_ascii=False, indent=1))
    if a.top:
        db = connect(cfg)
        for r in db.execute("select name, segment, summary from customer_profile order by purchases desc limit ?", (a.top,)):
            print(r["name"], "|", r["segment"], "|", r["summary"])
    if a.segments:
        db = connect(cfg)
        c = Counter()
        for r in db.execute("select segment from customer_profile"):
            for s in (r["segment"] or "").split(","):
                c[s] += 1
        print(dict(c.most_common()))
