#!/usr/bin/env python3
"""What our forum sign should lead with right now (user 11-27: "패턴과 페르소나로 사람들이 더 오게").

Why the sign matters: a customer's visit starts with the newest forum posts (house/customer.py forum(): limit 25, each
cut to 240 characters, the whole list cut to 2,500 characters, so about the newest 7-8 posts). Over 4,636 visits with a
purchase (11-24..27), visits that saw our sign among those posts bought from us 40.6% of the time, others 32.0%. Posts
arrive 6.6 a minute, a shop may post once in 5 minutes, so only the first 240 characters of one post in five minutes
count. Visit starts are spread evenly over time (no batch to aim at); time of day and neighbours' co-presence showed
no clear effect; market days no lift; paydays +9% (shrunk; urge +0.2 in house/persona_world.py).

So the sign leads with what the households IN TOWN NOW are due for (ops/needs.py due x customer_presence), held by us
in grade A/B, one price each (the latest quote within 30 minutes), by name (no SKU codes: they cost characters).

Writes state/forum_focus.json {"built_at", "in_town", "due_in_town", "items": [{sku, name, short, price, grade, due}],
"payday", "market_day", "text"}; the agent's sign tool reads it (task after the owner approves the text).

    .venv/bin/python ops/forum_focus.py          build and print the sign text
"""
import json
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

LIMIT = 240


def market_db_jsonl(path, tail=20000):
    out = []
    try:
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[-tail:]:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def short_name(n):
    n = re.sub(r"\[[^\]]*\]\s*", "", n or "")
    n = re.sub(r"\s*\(.*?\)|/.*$", "", n)
    words = n.split()
    out = " ".join(words[:3])
    return out[:16]


SKU_CAP = {"G02f9f99c": 0.70}     # the handler's built-in cap (state/a2a_price_base.py)


def _floor(cost, margin, any_money=False):
    """Smallest price (rounded up to 10) whose net of the market fee (1% + 210) covers cost x margin."""
    need = 1 if any_money else int(float(cost) * margin) + 1
    lo, hi = 0, 10 ** 8
    while lo < hi:
        mid = (lo + hi) // 2
        if mid - mid // 100 - 210 >= need:
            hi = mid
        else:
            lo = mid + 1
    return ((lo + 9) // 10) * 10


def policy_price(u, shelf_h, P, now):
    """The handler's standard quote for one unit, from the price settings alone (state/a2a_price_base.py pr_quote:
    level by kind/grade/life + category adj + stale markdown + sku cap, floor, params price.match cap). No customer
    discounts and no observed quotes go in.

    Why (review 11-27 23:40): the sign printed the cheapest quote of the last hour and the handler then held every quote
    at or under the printed price for 30 minutes, so each one-off discount (second item -3%, haggle) became the next
    printed price: a ratchet that only went down. In three hours 씻어나온쌀 5kg fell 20,150 -> 16,380 -> 14,050 ->
    13,620 (cost + 8%) and 새청무 쌀 18,480 -> 17,290 while the market paid 18,810-19,475."""
    pr = P.get("price") or {}
    lp, cost = int(u.get("list_price") or 0), float(u.get("cost") or 0)
    g = str(u.get("grade") or "B")[:1].upper()
    left = (float(u["expires_at"]) - now) / 3600 if u.get("expires_at") else None
    goods = u.get("kind") == "goods" or (left is None and u.get("kind") != "food")
    last = False
    if goods:
        m = float((pr.get("goods") or {}).get(g, {"A": 0.84, "B": 0.72}.get(g, 0.50)))
    elif (shelf_h is not None and shelf_h <= 168) or (shelf_h is None and left is not None and left <= 168):
        m = float((pr.get("fresh") or {}).get(g, {"A": 0.80, "B": 0.70}.get(g, 0.58)))
        if left is not None and left < float(pr.get("fresh_last_hours", 6)):
            m, last = float(pr.get("fresh_last_m", 0.45)), True
    else:
        d = (left or 0) / 24
        ll = pr.get("long_life") or {}
        m = float(ll.get("d14", 0.84)) if d >= 14 else float(ll.get("d5", 0.72)) if d >= 5 else float(ll.get("short", 0.60))
        last = d < 1
        if g == "C":
            m = min(m, float(ll.get("C", 0.50)))
    leaf = re.sub(r"\([^)]*\)", "", str(u.get("category") or "").split(">")[-1].split("|")[-1]).strip()
    adj = (pr.get("adj") or {}).get(leaf)
    m += max(-0.15, min(0.15, float(adj))) if isinstance(adj, (int, float)) else 0.0
    if not last and u.get("supplied_at"):
        try:
            age = (now - float(u["supplied_at"])) / 3600
            st = P.get("stale") or {}
            m += float(st.get("h48", -0.20)) if age > 48 else float(st.get("h24", -0.10)) if age > 24 else 0.0
        except (TypeError, ValueError):
            pass
    cap = {**SKU_CAP, **(pr.get("sku_cap") or {})}.get(u.get("sku"))
    if cap is not None:
        m = min(m, float(cap))
    m = min(m, 1.0)
    price = int(round(lp * m / 10)) * 10
    floor = _floor(cost, float(pr.get("floor_margin", 1.08)), any_money=last)
    price = max(price, floor)
    if lp and price > lp:
        price = max(floor, lp)
    e = (pr.get("match") or {}).get(u.get("sku"))
    tg = (e.get(g) if e.get(g) is not None else e.get("*")) if isinstance(e, dict) else None
    if tg is not None and lp:
        m2 = min(m, float(tg) - float(pr.get("match_gap", 0.01)))
        p2 = max(int(round(lp * m2 / 10)) * 10, _floor(cost, float(pr.get("match_min_margin", 1.10))), floor)
        cp = int(lp * float(tg) / 10) * 10
        if p2 > cp:
            p2 = max(cp, floor)
        price = min(price, p2)
    # 12-09: the price tool sells the A/B units of clear.ab_out_sku at cost x ratio (owner 12-08 "16개 30%로"), but the sign
    # still printed the standard price (전자레인지 선반 B 132,000 on the forum, 37,280 in the quote), so the cut was
    # never seen before the unit turned C. Print what the tool quotes.
    r_ = ((P.get("clear") or {}).get("ab_out_sku") or {}).get(u.get("sku"))
    if r_ is not None and g != "C" and cost:
        p3 = max(int(round(cost * float(r_) / 10.0)) * 10, 100)
        price = min(price, min(p3, lp) if lp else p3)
    return price


def _days(left_h):
    return "" if left_h is None else (f"({int(left_h // 24)}일)" if left_h >= 48 else f"({int(left_h)}시간)")


def rotation_now(P, now):
    """11-29 01:55 (owner '응 1 2 3 다 진행해줘', 3번): appliances sold 05-14 KST and almost never 22-04, so the sign
    rotation follows the hour: params forum_focus_rotation_by_hour = [{"from": h0, "to": h1, "rotation": [...]}, ...]
    (KST, to exclusive, may wrap past midnight); no match or no table -> forum_focus_rotation."""
    h = time.gmtime(now + 9 * 3600).tm_hour
    for r in P.get("forum_focus_rotation_by_hour") or []:
        a, b = int(r.get("from", 0)), int(r.get("to", 24))
        if (a <= h < b) if a < b else (h >= a or h < b):
            if r.get("rotation"):
                return r["rotation"]
    return P.get("forum_focus_rotation") or ["ab_text", "text", "ab_mix"]


def build(cfg, now=None):
    """Review 11-27 23:40. Every price printed here is the policy price of the unit named (policy_price), so the sign no
    longer feeds on its own locked quotes. Texts:
      text       '[yms979] 오늘 장보기: ...'      what the households in town are due for (owner-approved format)
      ab_text    '[yms979 신선 A·B] ...'          profit lines first, then our best sellers (owner-approved format)
      ab_mix     ab_text + '이런 것도 있어요'      two A/B items unsold for 24 h (owner-approved format)
      core_draft the proposed single format (rice first, days left, two month-long C goods, 'no pushing') - a draft until
                 the owner approves it (params.forum_core.approved), then also written as core_text
    The combo, new, leader, clear and bulk-clearance posts are retired: 308 posts in 30 h lifted the customers writing to
    us from 2.99 to 3.70 in the 3 minutes after a post, but the bulk-clearance post did not (3.73 -> 3.20, n = 15), and
    at the market's C price most of its lines are no longer 'below cost'."""
    now = now or time.time()
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    try:
        t = db.execute("select max(ts) from customer_presence").fetchone()[0]
        town = {n for (n,) in db.execute("select name from customer_presence where ts=?", (t,))}
        names = {r[0]: r[1] for r in db.execute("select sku, name from catalog")}
        shelf = {r[0]: r[1] for r in db.execute("select sku, shelf_hours from catalog")}
        vil = json.loads((db.execute("select data from village order by ts desc limit 1").fetchone() or ["{}"])[0])
        mine = set()
        for (x,) in db.execute("select data from ledger where kind='supply' and ts>=?", (now - 14 * 86400,)):
            x = json.loads(x)
            if x.get("shop") == cfg.get("name", "yms979"):
                mine.update(x.get("units") or [])
        sold24 = Counter()
        for (x,) in db.execute("select data from ledger where kind='settle' and ts>=?", (now - 86400,)):
            x = json.loads(x)
            if x.get("unit") in mine and str(x.get("grade") or "")[:1] in ("A", "B"):
                sold24[x.get("sku")] += 1
    finally:
        db.close()
    P = S.read_json(OPS / "params.json", {}) or {}
    fl = (P.get("depth") or {}).get("flow") or {}
    nd = S.read_json(cfg["dir"] / "state" / "needs.json", {}) or {}
    due = nd.get("due") or {}
    due_n = Counter(s for n in town for s in (due.get(n) or []))
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    short = (P.get("forum_leaders") or {}).get("short") or {}
    disp = (S.read_json(cfg["dir"] / "state" / "aliases.json", {}) or {}).get("display") or {}
    nm = lambda s_: short.get(s_) or disp.get(s_) or short_name(names.get(s_))   # noqa: E731

    def left_h(u):
        return (float(u["expires_at"]) - now) / 3600 if u.get("expires_at") else None

    # per SKU the freshest A/B unit whose policy price is competitive: not under cost x1.05, and not over the market's
    # 3 h average sale price x1.08 (x1.30 for grade A, the average being mostly grade B). A unit bought too dear is
    # floor-bound above the market (kimchi B at 9,580 against a market 8,680) and is not what the sign should print.
    mavg = (P.get("price") or {}).get("market_avg") or {}
    cand = {}
    for u in inv:
        if str(u.get("grade") or "")[:1] in ("A", "B") and (left_h(u) is None or left_h(u) >= 6):
            cand.setdefault(u.get("sku"), []).append(u)
    ab = {}
    for k, us in cand.items():
        for u in sorted(us, key=lambda u: -(left_h(u) or 1e9)):
            pr_ = policy_price(u, shelf.get(k), P, now)
            g_ = str(u["grade"])[:1]
            avg_ = float((mavg.get(k) or {}).get("avg") or 0)
            if pr_ < float(u.get("cost") or 0) * 1.05 or (avg_ and pr_ > avg_ * (1.30 if g_ == "A" else 1.08)):
                continue
            ab[k] = {"sku": k, "grade": g_, "price": pr_, "left": left_h(u), "name": nm(k)}
            break
    core = [k for k in (fl.get("core") or {}) if k in ab]
    by_sales = [k for k, _ in sold24.most_common(40) if k in ab]
    by_need = [k for k, _ in due_n.most_common(20) if k in ab]

    def fit(head, keys, tail, fmt):
        for i in range(len(keys), 0, -1):
            cand = head + " · ".join(fmt(ab[k]) for k in keys[:i]) + tail
            if len(cand) <= LIMIT:
                return cand, {k: ab[k]["price"] for k in keys[:i]}
        return "", {}
    plain = lambda it: f"{it['name']} {it['grade']} {it['price']:,}원"                      # noqa: E731
    dated = lambda it: f"{it['name']} {it['grade']} {it['price']:,}원{_days(it['left'])}"    # noqa: E731
    head = "월급날 장보기" if vil.get("payday") else ("장날 장보기" if vil.get("market_day") else "오늘 장보기")
    text, pm_text = fit(f"[yms979] {head}: ", by_need, " — 한 상품 한 가격, 말씀하시면 바로 결제서 드려요", plain)
    order = list(dict.fromkeys(core + by_sales))
    abtext, pm_ab = fit("[yms979 신선 A·B] ", order, " — 기한 넉넉한 A·B를 먼저 드려요, 말씀하시면 바로 결제서", plain)
    slow = [k for k in sorted(ab) if not sold24[k] and k not in core]
    mix, pm_mix = "", {}
    if slow:
        k0 = int(now // 300) * 2 % len(slow)
        pick = [slow[(k0 + j) % len(slow)] for j in range(min(2, len(slow)))]
        tail = " | 이런 것도 있어요: " + " · ".join(f"{ab[k]['name']} {ab[k]['price']:,}원" for k in pick) + " — 말씀하시면 바로 결제서"
        mix, pm_mix = fit("[yms979 신선 A·B] ", order, tail, plain)
        pm_mix.update({k: ab[k]["price"] for k in pick} if mix else {})
    # month-long goods in grade C with 3+ days left, at the handler's C price (max(cost x c_any_ratio, list x c_list_min))
    clr = P.get("clear") or {}
    cgoods = {}
    for u in inv:
        lh = left_h(u)
        if str(u.get("grade") or "")[:1] != "C" or lh is None or lh < 72 or (shelf.get(u.get("sku")) or 0) < 700:
            continue
        pc = max(float(u.get("cost") or 0) * float(clr.get("c_any_ratio", 0.6)), int(u.get("list_price") or 0) * float(clr.get("c_list_min", 0.45)))
        pc = max(10, int(round(pc / 10)) * 10)
        k = u.get("sku")
        if k not in cgoods or lh < cgoods[k]["left"]:           # the unit the handler gives first expires soonest
            cgoods[k] = {"sku": k, "price": pc, "left": lh, "name": nm(k), "n": 0}
    for u in inv:
        if u.get("sku") in cgoods and str(u.get("grade") or "")[:1] == "C":
            cgoods[u["sku"]]["n"] += 1
    ctail = ""
    cs = sorted(cgoods.values(), key=lambda x: -x["n"])[:2]
    if cs:
        ctail = " | 알뜰 C: " + " · ".join(f"{x['name']} {x['price']:,}원{_days(x['left'])}" for x in cs)
    order2 = list(dict.fromkeys(core + by_need + by_sales))
    core_draft, pm_core = fit("[yms979] ", order2, ctail + " — 없는 건 없다고 말씀드려요. 첫 답에 결제서", dated)
    fc = P.get("forum_core") or {}
    core_text = core_draft if fc.get("approved") else ""
    if core_text and not pm_core:
        # 11-28 (unattended): no A/B unit passed the price checks, so the sign would name no item. Fall back to the
        # approved A/B signs; with nothing to name, post nothing rather than an empty sign.
        core_text, pm_core = (mix, pm_mix) if pm_mix else (abtext, pm_ab) if pm_ab else ("", {})
    # 11-28 04:10 owner approved the appliance sign ("응 그 문안으로 올려줘"): while we hold an A unit of the fridge, the
    # sign leads with it at the price the handler really quotes (params.forum_fridge.price, set from a probe), then the
    # core lines that fit. Exact approved wording; nothing is claimed while the fridge is not on the shelf.
    # 11-28 06:25 owner approved the appliance sign ("응 그 문안으로 바꿔줘"): every appliance on the shelf (A units),
    # each at the handler's own price (policy_price: goods A 0.86 of list = the probed 558,140 for the fridge), then the
    # core lines that fit. Nothing is named that is not on the shelf.
    fa = P.get("forum_appliances") or {}
    labels = {k: v for k, v in (fa.get("labels") or {}).items() if not str(k).startswith("_")}
    if fa.get("approved") and labels:
        heads = []
        for k, lab in labels.items():
            us_ = sorted([u for u in inv if u.get("sku") == k and str(u.get("grade") or "")[:1] in ("A", "B")],
                         key=lambda u: str(u.get("grade") or "B"))           # the best grade we hold, with its own price
            if us_:
                pr_ = policy_price(us_[0], shelf.get(k), P, now)
                heads.append((k, f"{lab} {str(us_[0]['grade'])[:1]} {pr_:,}원", pr_))
        if heads:
            fhead = "[yms979] 가전 들어왔어요(72시간 보증): " + " · ".join(h[1] for h in heads) + " · "
            ftail = " — 고장 난 가전 바꾸실 분, 첫 답에 결제서 드려요."
            ft, fpm = fit(fhead, [k for k in core if k not in labels], ftail, plain)
            if not ft:
                ft, fpm = fhead.rstrip(" · ") + ftail, {}
            core_text, pm_core = ft, dict(fpm, **{h[0]: h[2] for h in heads})
    # 12-02 (owner "응 올려줘"): the regulars' 3% sign, the exact approved text (params.forum_member.text), posted only while the
    # discount is on (params.member.loyal_discount); its slot is "member_text" in the rotation. No prices: nothing to lock.
    fm = P.get("forum_member") or {}
    member_text = str(fm.get("text") or "")[:LIMIT] if fm.get("approved") and float((P.get("member") or {}).get("loyal_discount") or 0) > 0 else ""
    # 12-02 12:10 (owner "응 포럼 글 올리고"): the arrival sign for customers who were promised an item. Exact approved text,
    # the names filled with promised SKUs that have a fresh A/B unit on the shelf and a customer still waiting
    # (state/promises.json). It says "3% more off for those who waited", so it goes out only once the handler really
    # gives that (an offer with prm in state/offers.jsonl in the last 6 h, agent task #457): a sign must not promise
    # what the shop does not do yet.
    arrive_text = ""
    fa = P.get("forum_arrive") or {}
    try:
        if fa.get("approved"):
            pj = S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}
            ps = (pj.get("skus") or {}) if now - float(pj.get("built_at") or 0) < 1800 else {}
            fresh_ = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
            live = False
            for line in (cfg["dir"] / "state" / "offers.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()[-3000:]:
                if '"prm"' in line:
                    try:
                        o_ = json.loads(line)
                    except ValueError:
                        continue
                    if o_.get("prm") and (o_.get("t") or 0) > now - 6 * 3600:
                        live = True
                        break
            got = sorted((s_ for s_ in ps if fresh_[s_] > 0), key=lambda s_: -int(ps[s_].get("n") or 0))[:int(fa.get("max_items", 4))]
            if live and got:
                short_ = (P.get("forum_leaders") or {}).get("short") or {}
                arrive_text = str(fa.get("text") or "").replace("{items}", "·".join(short_.get(s_) or short_name(names.get(s_) or ps[s_].get("name") or "") for s_ in got))[:LIMIT]
    except Exception as e:  # noqa: BLE001
        print("forum arrive", e, flush=True)
    # 12-02 19:20 owner ("부정적인 인식으로 남은 손님을 ... 포럼에 올려서 유도해줘"): a win-back sign for customers whose last
    # feeling about us is bad (promises.json "sad"), naming the items they asked for that now have a fresh A/B unit. It
    # takes the arrival sign's slot. It says "3% more off for those who were let down", so it goes out only while the
    # handler really gives that to a "sad" customer (an offer with prm for a name in "sad" in the last 6 h, agent task #465).
    try:
        fw = P.get("forum_winback") or {}
        if fw.get("approved"):
            pj = S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}
            sad = (pj.get("sad") or {}) if now - float(pj.get("built_at") or 0) < 1800 else {}
            fresh_ = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
            live = False
            for line in (cfg["dir"] / "state" / "offers.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()[-3000:]:
                if '"prm"' in line:
                    try:
                        o_ = json.loads(line)
                    except ValueError:
                        continue
                    if o_.get("prm") and o_.get("who") in sad and (o_.get("t") or 0) > now - 6 * 3600:
                        live = True
                        break
            want = Counter(v.get("sku") for v in sad.values() if v.get("sku") and not v.get("probe"))
            got = [s_ for s_, _ in want.most_common() if fresh_[s_] > 0][:int(fw.get("max_items", 4))]
            if live and len(got) >= int(fw.get("min_items", 2)):
                short_ = (P.get("forum_leaders") or {}).get("short") or {}
                arrive_text = str(fw.get("text") or "").replace("{items}", "·".join(short_.get(s_) or short_name(names.get(s_) or "") for s_ in got))[:LIMIT]
    except Exception as e:  # noqa: BLE001
        print("forum winback", e, flush=True)
    # 12-03 16:50 owner ("포럼에 ... 새롭게 들어올 물품들에 대해서도 얘기해 유입이 되도록 ... 우리가 다루는 물품이 많으니까
    # 한번에 못 올리잖아. 나눠서 올리는거야"): two drafts, posted only once approved (params.forum_shelf / forum_incoming
    # .approved), then written as shelf_text / incoming_text for the rotation.
    #   shelf: every A/B item we can quote, grouped by catalog category and cut into chunks that fit one post; each pass of
    #          the rotation shows the next chunk, so the whole shelf is named over a few hours
    #   incoming: what the next window buys first (state/draw_order.json: promised items, then lines with no A/B unit)
    fsh, finc = P.get("forum_shelf") or {}, P.get("forum_incoming") or {}
    shelf_draft, pm_shelf, incoming_draft, new_draft, pm_new = "", {}, "", "", {}
    try:
        db2 = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
        leafs = {r[0]: r[1] for r in db2.execute("select sku, leaf from catalog")}
        food_leafs = {r[0] for r in db2.execute("select distinct leaf from catalog where kind='food'")}
        db2.close()
        cut = lambda t_: t_ if len(t_) <= 14 else t_[:13].rstrip() + "…"      # noqa: E731
        plain = lambda it: f"{cut(it['name'])} {it['grade']} {it['price']:,}원"   # noqa: E731
        groups = {}
        for k in sorted(ab, key=lambda k_: (-sold24[k_], k_)):
            groups.setdefault(leafs.get(k) or "기타", []).append(k)
        chunks, cur, cur_l = [], [], None
        for lf, ks in sorted(groups.items(), key=lambda kv: -sum(sold24[k_] for k_ in kv[1])):
            for k in ks:
                trial = cur + [k]
                txt = "[yms979] 지금 있어요 (0/0): " + " · ".join(plain(ab[k_]) for k_ in trial) + " — 말씀하시면 바로 결제서"
                if len(txt) > LIMIT and cur:
                    chunks.append(cur)
                    cur = [k]
                else:
                    cur = trial
        if cur:
            chunks.append(cur)
        if chunks:
            # 12-03 18:00 (owner "3번도 해줘"): the chunk advances once per shelf post actually made (the sign tool's
            # state/forum_posted.json), not by the clock - empty slots shortened the pass and 7/7 went out twice (17:21, 17:53)
            ix = S.read_json(cfg["dir"] / "state" / "forum_shelf_ix.json", {}) or {}
            posted = [x for x in (S.read_json(cfg["dir"] / "state" / "forum_posted.json", []) or [])
                      if isinstance(x, dict) and x.get("key") == "shelf_text"]
            last_t = max((int(x.get("t") or 0) for x in posted), default=0)
            i_ = int(ix.get("i") or 0)
            if last_t > int(ix.get("last_t") or 0):
                i_ += 1
                S.write_json_atomic(cfg["dir"] / "state" / "forum_shelf_ix.json", {"i": i_, "last_t": last_t})
            i = i_ % len(chunks)
            ks = chunks[i]
            shelf_draft = (f"[yms979] 지금 있어요 ({i + 1}/{len(chunks)}): " + " · ".join(plain(ab[k_]) for k_ in ks)
                           + " — 말씀하시면 바로 결제서")[:LIMIT]
            pm_shelf = {k_: ab[k_]["price"] for k_ in ks}
        do_ = (S.read_json(cfg["dir"] / "state" / "draw_order.json", {}) or {}).get("order") or []
        fresh2 = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
        inc = [d for d in do_ if (d.get("must") or (fresh2[d.get("sku")] == 0 and (d.get("mkt24") or 0) >= 20))
               and (leafs.get(d.get("sku")) in food_leafs)]
        names_inc = list(dict.fromkeys(cut(nm(d["sku"])) for d in inc if names.get(d.get("sku"))))[:int(finc.get("max_items", 8))]
        if names_inc:
            incoming_draft = ("[yms979] 다음 입고 때 A·B로 들여오려는 물건: " + " · ".join(names_inc)     # owner-approved
                              + " — 찾으시는 분은 물어봐 주세요, 들어오면 바로 챙겨 드려요")[:LIMIT]         # 12-03 wording
        # 12-03 17:00 owner "새로운 물품을 들이게 되면 그것도 올려줘": A/B units bought in the last hour of SKUs we held no
        # A/B unit of in the 24 h before (new lines and restocked gaps), at the price the sign locks. Draft until approved.
        recent = {}
        for x in market_db_jsonl(cfg["dir"] / "state" / "buys.jsonl"):
            if x.get("took") and x.get("sku") and (x.get("t") or 0) >= now - 26 * 3600:
                recent.setdefault(x["sku"], []).append(x["t"])
        new_ks = [k for k, ts in recent.items() if max(ts) >= now - 3600 and not any(now - 25 * 3600 <= t_ < now - 3600 for t_ in ts)
                  and k in ab and leafs.get(k) in food_leafs]
        new_ks.sort(key=lambda k_: -sold24[k_])
        if new_ks:
            for i_ in range(len(new_ks), 0, -1):
                t_ = "[yms979] 새로 들어왔어요(A·B): " + " · ".join(plain(ab[k_]) for k_ in new_ks[:i_]) + " — 말씀하시면 바로 결제서"
                if len(t_) <= LIMIT:
                    new_draft, pm_new = t_, {k_: ab[k_]["price"] for k_ in new_ks[:i_]}
                    break
    except Exception as e:  # noqa: BLE001
        print("forum shelf/incoming", e, flush=True)
    # owner 12-08 ~16:10 "응 올려줘" (C clearance sign; C out first, [[clear.c_out]]): every grade C unit we hold at the price
    # the price tool quotes (cost x clear.c_any_ratio_sku, floor 100), in chunks: goods, food that expires before the
    # close (with its date), food that outlasts it. Key clear_text: the price tool treats a clear_text post as a C post, so
    # its prices cap C quotes only. Empty when clear.c_out is off or no C unit is left (the slot then shows `text`).
    clear_text, pm_clear = "", {}
    c_tail_names, c_abs = [], 0
    try:
        fco, clr_ = P.get("forum_cout") or {}, P.get("clear") or {}
        c_abs = int((clr_.get("c_out") or {}).get("abs_price") or 0)     # owner 12-09 "모든 C 재고를 1원에": one price for all C
        if fco.get("approved") and (clr_.get("c_out") or {}).get("on"):
            rs_, lab_ = clr_.get("c_any_ratio_sku") or {}, fco.get("labels") or {}
            close_ = float(fco.get("close_ts") or 0)
            cu = {}
            for u in inv:
                k = u.get("sku")
                if str(u.get("grade") or "")[:1].upper() != "C" or k not in rs_ or not u.get("cost"):
                    continue
                pr = max(int(round(float(u["cost"]) * float(rs_[k]) / 10.0)) * 10, 100)
                if u.get("list_price"):
                    pr = min(pr, int(u["list_price"]))
                if c_abs >= 1:
                    pr = c_abs
                c_ = cu.setdefault(k, {"n": 0, "price": pr, "exp": [], "food": u.get("kind") == "food", "cost": 0.0})
                c_["n"] += 1
                c_["price"], c_["cost"] = min(c_["price"], pr), max(c_["cost"], float(u["cost"]))
                if u.get("expires_at"):
                    c_["exp"].append(float(u["expires_at"]))
            kst = lambda t_: time.gmtime(t_ + 9 * 3600)                 # noqa: E731
            def c_item(k, dated):
                c_ = cu[k]
                t_ = f"{lab_.get(k) or short_name(names.get(k) or '')} {c_['price']:,}원"
                if dated and c_["exp"]:
                    a_, b_ = kst(min(c_["exp"])), kst(max(c_["exp"]))
                    t_ += (f"({a_.tm_mon}/{a_.tm_mday}까지)" if (a_.tm_mon, a_.tm_mday) == (b_.tm_mon, b_.tm_mday)
                           else f"({a_.tm_mon}/{a_.tm_mday}~{b_.tm_mday})" if a_.tm_mon == b_.tm_mon
                           else f"({a_.tm_mon}/{a_.tm_mday}~{b_.tm_mon}/{b_.tm_mday})")
                return t_
            order = sorted(cu, key=lambda k_: -cu[k_]["cost"])
            c_tail_names = [lab_.get(k_) or short_name(names.get(k_) or "") for k_ in order]
            parts = [("[yms979] C등급 창고 정리: ", lambda ks: " — 창고 비우느라 이 값입니다. " + ("각 1개, " if all(cu[k_]["n"] == 1 for k_ in ks) else "")
                      + "말씀하시면 바로 결제서 드려요.", False, [k for k in order if not cu[k]["food"]]),
                     ("[yms979] C등급 식품 정리(기한 그대로 알려 드려요): ", lambda ks: " — 말씀하시면 바로 결제서 드려요.", True,
                      [k for k in order if cu[k]["food"] and not (close_ and cu[k]["exp"] and min(cu[k]["exp"]) >= close_)]),
                     ("[yms979] C등급 식품 정리(기한 그대로 알려 드려요): ", lambda ks: " (모두 12/15 이후까지) — 말씀하시면 바로 결제서 드려요.", False,
                      [k for k in order if cu[k]["food"] and close_ and cu[k]["exp"] and min(cu[k]["exp"]) >= close_])]
            c_chunks = []
            for head, tail, dated, ks in parts:
                cur = []
                for k in ks:
                    if cur and len(head + " · ".join(c_item(k_, dated) for k_ in cur + [k]) + tail(cur + [k])) > LIMIT:
                        c_chunks.append((head, tail, dated, cur))
                        cur = [k]
                    else:
                        cur = cur + [k]
                if cur:
                    c_chunks.append((head, tail, dated, cur))
            if c_chunks:
                ixc = S.read_json(cfg["dir"] / "state" / "forum_clear_ix.json", {}) or {}
                last_c = max((int(x.get("t") or 0) for x in (S.read_json(cfg["dir"] / "state" / "forum_posted.json", []) or [])
                              if isinstance(x, dict) and x.get("key") == "clear_text"), default=0)
                ic = int(ixc.get("i") or 0)
                if last_c > int(ixc.get("last_t") or 0):
                    ic += 1
                    S.write_json_atomic(cfg["dir"] / "state" / "forum_clear_ix.json", {"i": ic, "last_t": last_c})
                head, tail, dated, ks = c_chunks[ic % len(c_chunks)]
                clear_text = (head + " · ".join(c_item(k_, dated) for k_ in ks) + tail(ks))[:LIMIT]
                pm_clear = {k_: cu[k_]["price"] for k_ in ks}
    except Exception as e:  # noqa: BLE001
        print("forum clear", e, flush=True)
    shelf_text = shelf_draft if fsh.get("approved") else ""
    incoming_text = incoming_draft if finc.get("approved") else ""
    newin_text = new_draft if (P.get("forum_newin") or {}).get("approved") else ""
    # owner 12-09 15:30 "모든 C 재고를 1원에 팔고, 포럼에 마지막부분에 그 부분을 추가해줘": one closing sentence on every
    # rotation text while C is held at clear.c_out.abs_price, with as many C item names as fit in LIMIT (goods C are shown
    # only when named, so the names tell customers what to ask for). Off until forum_cout.tail_approved (owner sees the
    # text first); a text with no room keeps its old form. tail_draft always shows what would be added to `text`.
    def c_tail(t_):
        if not (t_ and c_abs >= 1 and c_tail_names):
            return ""
        base, best = f" ※ C등급은 전 품목 {c_abs:,}원", ""
        i0_ = (int(now // 1800) * 5) % len(c_tail_names)                 # other names every half hour: all C items get named
        ns_ = c_tail_names[i0_:] + c_tail_names[:i0_]
        for n_ in range(len(ns_) + 1):
            cand = base + (f"({'·'.join(ns_[:n_])}{' 등' if n_ < len(ns_) else ''}), 이름으로 찾아 주세요." if n_ else ".")
            if len(t_) + len(cand) > LIMIT:
                break
            best = cand
        return best
    tail_draft = c_tail(text)
    if (P.get("forum_cout") or {}).get("tail_approved"):
        text, core_text, shelf_text, newin_text, member_text = (t_ + c_tail(t_) for t_ in (text, core_text, shelf_text, newin_text, member_text))
    out = {"built_at": int(now), "in_town": len(town), "due_in_town": sum(1 for n in town if due.get(n)),
           "c_tail_draft": tail_draft,
           "text": text, "ab_text": abtext, "ab_mix": mix, "core_draft": core_draft, "core_text": core_text,
           "member_text": member_text, "arrive_text": arrive_text,
           "shelf_draft": shelf_draft, "shelf_text": shelf_text, "incoming_draft": incoming_draft, "incoming_text": incoming_text,
           "newin_draft": new_draft, "newin_text": newin_text,
           # retired keys stay empty so the sign tool's rotation skips them
           "clear_text": clear_text, "leader_text": "", "combo_text": "", "new_text": "", "dispose_text": "", "fresh_draft": "",
           # sku -> A/B price each text prints; the sign tool saves the posted map and the handler holds quotes at or
           # under it for params.forum_price_lock minutes (C prices are not locked through an A/B post)
           "price_map": {"text": pm_text, "ab_text": pm_ab, "ab_mix": pm_mix, "core_text": pm_core, "shelf_text": pm_shelf if shelf_text else {}, "newin_text": pm_new if newin_text else {},
                         "clear_text": pm_clear},
           "rotation": [k_ if k_ != "clear_text" or clear_text else "text" for k_ in rotation_now(P, now)],
           "items": [{"sku": k, "name": names.get(k), "short": ab[k]["name"], "price": ab[k]["price"], "grade": ab[k]["grade"], "due": due_n[k]} for k in by_need[:8]],
           "payday": bool(vil.get("payday")), "market_day": bool(vil.get("market_day"))}
    q = cfg["dir"] / "state" / "forum_focus.json"
    tmp = q.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(q)
    return out


if __name__ == "__main__":
    o = build(S.config())
    print(f"in town {o['in_town']}, due {o['due_in_town']}")
    for k in ("text", "ab_text", "ab_mix", "core_draft"):
        print(f"\n{k} ({len(o[k])}자) {o[k]}")
