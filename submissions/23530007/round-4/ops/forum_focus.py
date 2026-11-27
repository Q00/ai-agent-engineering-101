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


def short_name(n):
    n = re.sub(r"\[[^\]]*\]\s*", "", n or "")
    n = re.sub(r"\s*\(.*?\)|/.*$", "", n)
    words = n.split()
    out = " ".join(words[:3])
    return out[:16]


def combo_text(new_parts, clear_parts):
    """Owner-approved format (11-27 15:20): '[yms979] 새로 들임: ... | 떨이(오늘까지): ... — 말씀하시면 바로 결제서',
    as many of both as fit in the 240 visible characters; one part alone when the other is empty."""
    head, mid, tail = "[yms979] 새로 들임: ", " | 떨이: ", " — 말씀하시면 바로 결제서"
    best = ""
    for i in range(len(new_parts), -1, -1):
        for j in range(len(clear_parts), -1, -1):
            if not i and not j:
                continue
            if i and j:
                t = head + " · ".join(new_parts[:i]) + mid + " · ".join(clear_parts[:j]) + tail
            elif i:
                t = head + " · ".join(new_parts[:i]) + tail
            else:
                t = "[yms979] 떨이: " + " · ".join(clear_parts[:j]) + tail
            if len(t) <= LIMIT and (len(t) > len(best) or (i and j and not ("|" in best))):
                if not best or ("|" in t) >= ("|" in best):
                    best = t
    return best


def build(cfg, now=None):
    now = now or time.time()
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    try:
        t = db.execute("select max(ts) from customer_presence").fetchone()[0]
        town = {n for (n,) in db.execute("select name from customer_presence where ts=?", (t,))}
        names = {r[0]: r[1] for r in db.execute("select sku, name from catalog")}
        vil = json.loads((db.execute("select data from village order by ts desc limit 1").fetchone() or ["{}"])[0])
    finally:
        db.close()
    nd = S.read_json(cfg["dir"] / "state" / "needs.json", {}) or {}
    due = nd.get("due") or {}
    c = Counter(s for n in town for s in (due.get(n) or []))
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    good = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
    price, grade, cprice = {}, {}, {}
    ab_units = {u.get("unit"): str(u.get("grade"))[:1] for u in inv if str(u.get("grade") or "")[:1] in ("A", "B")}
    qgrade = {}   # grade of the unit behind price[sku], so the label matches the price
    pmap_clear, pmap_leader, pmap_new, pmap_dispose = {}, {}, {}, {}   # sku -> price written in each sign text
    p = cfg["dir"] / "state" / "offers.jsonl"
    if p.exists():
        with open(p, "rb") as f:
            lines = f.readlines()[-3000:]
        for raw in lines:
            try:
                o = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            # 11-27 18:50: only quotes of A/B units (the 'text' post put egg C's 3,470 behind an 'A' label; the
            # handler then held egg A, cost 8,450, at 3,470 under the posted-price lock)
            if o.get("t", 0) >= now - 1800 and o.get("sku") and o.get("price") and ab_units and o.get("unit") in ab_units \
                    and float(o.get("cost") or 0) and int(o["price"]) >= float(o["cost"]) * 1.05:   # never post A/B below cost
                price[o["sku"]] = int(o["price"])
                qgrade[o["sku"]] = ab_units[o["unit"]]
            if o.get("t", 0) >= now - 3600 and o.get("unit") and o.get("price"):
                cprice[o["unit"]] = int(o["price"])
    for u in inv:
        g = str(u.get("grade") or "")[:1]
        if g in ("A", "B") and (u.get("sku") not in grade or g == "A"):
            grade[u.get("sku")] = g
    items = []
    for s, n in c.most_common(20):
        if good.get(s) and price.get(s):
            items.append({"sku": s, "name": names.get(s), "short": short_name(names.get(s)), "price": price[s],
                          "grade": qgrade.get(s) or grade.get(s), "due": n})
    head = "월급날 장보기" if vil.get("payday") else ("장날 장보기" if vil.get("market_day") else "오늘 장보기")
    parts, text = [], ""
    for it in items:
        parts.append(f"{it['short']} {it['grade']} {it['price']:,}원")
        cand = f"[yms979] {head}: " + " · ".join(parts) + " — 한 상품 한 가격, 말씀하시면 바로 결제서 드려요"
        if len(cand) > LIMIT:
            parts.pop()
            break
        text = cand
    # 11-27 (owner approved the format): a clearance line for C units with 3-48 h left, priced as quoted in the last hour
    cl, cparts, ctext = {}, [], ""
    for u in inv:
        push_ = set(((S.read_json(OPS / "params.json", {}) or {}).get("forum_push") or {}).get("skus") or [])
        if (str(u.get("grade") or "")[:1] != "C" and u.get("sku") not in push_) or not u.get("expires_at"):
            continue
        left = (float(u["expires_at"]) - now) / 3600
        pr = cprice.get(u.get("unit"))
        if 3 <= left <= 48 and pr and (u.get("sku") not in cl or left < cl[u["sku"]][0]):
            cl[u["sku"]] = (left, pr)
    push_ = set(((S.read_json(OPS / "params.json", {}) or {}).get("forum_push") or {}).get("skus") or [])
    for s_, (left, pr) in sorted(cl.items(), key=lambda kv: (kv[0] not in push_, kv[1][0]))[:8]:   # owner's push items first
        end_t = now + left * 3600 + 9 * 3600
        end = ("내일 " if time.gmtime(end_t).tm_yday != time.gmtime(now + 9 * 3600).tm_yday else "") + time.strftime("%H시", time.gmtime(end_t))
        cparts.append(f"{short_name(names.get(s_))} {pr:,}원(~{end})")
        pmap_clear[s_] = pr
        cand = "[yms979 떨이] 오늘 안에 드실 분께: " + " · ".join(cparts) + " — 기한 그대로 안내, 말씀하시면 바로 결제서"
        if len(cand) > LIMIT:
            cparts.pop()
            break
        ctext = cand
    # 11-27 (owner approved): the category leaders held in A/B, cheapest quoted unit price of the last hour, by short name
    short = ((S.read_json(OPS / "params.json", {}) or {}).get("forum_leaders") or {}).get("short") or {}
    lparts = []
    for s_, nm in short.items():
        us = [u for u in inv if u.get("sku") == s_ and str(u.get("grade") or "")[:1] in ("A", "B") and cprice.get(u.get("unit"))]
        if us:
            u = min(us, key=lambda u: cprice[u["unit"]])
            lparts.append(f"{nm} {str(u.get('grade'))[:1]} {cprice[u['unit']]:,}원")
            pmap_leader[s_] = cprice[u["unit"]]
    ltext = ""
    for i in range(len(lparts), 0, -1):
        cand = "[yms979 대표 상품] " + " · ".join(lparts[:i]) + " — 동네에서 많이 찾는 것, 한 상품 한 가격"
        if len(cand) <= LIMIT:
            ltext = cand
            break
    # 11-27 15:10 (owner: "떨이랑 새로운 물품 적극 홍보, 다른 글보다 먼저"): new items = what we opened today (fish, the
    # items other shops carry, trials: params depth.flow.expand + h24_allow) held in A/B with a quoted price. The text goes
    # out only once the owner approved its format (params forum_new.approved); until then the slot is skipped.
    pr_ = S.read_json(OPS / "params.json", {}) or {}
    fl_ = (pr_.get("depth") or {}).get("flow") or {}
    newset = list(dict.fromkeys(list(fl_.get("h24_allow") or {}) + list(fl_.get("expand") or [])))
    nparts = []
    for s_ in newset:
        us = [u for u in inv if u.get("sku") == s_ and str(u.get("grade") or "")[:1] in ("A", "B") and cprice.get(u.get("unit"))]
        if us:
            u = min(us, key=lambda u: cprice[u["unit"]])
            nm_ = short.get(s_) or short_name(names.get(s_))
            nparts.append(f"{nm_} {str(u.get('grade'))[:1]} {cprice[u['unit']]:,}원")
            pmap_new[s_] = cprice[u["unit"]]
    ntext = ""
    for i in range(len(nparts), 0, -1):
        cand = "[yms979 새로 들였어요] " + " · ".join(nparts[:i]) + " — 오늘 새로 들인 것, 한 상품 한 가격, 말씀하시면 바로 결제서"
        if len(cand) <= LIMIT:
            ntext = cand
            break
    draft_new = ntext
    nparts_plain = [__import__("re").sub(r" [AB] ([\d,]+원)$", r" \1", x) for x in nparts]
    if not (pr_.get("forum_new") or {}).get("approved"):
        ntext = ""
    # 11-27 17:50 (owner approved): bulk clearance of every C unit at cost x 0.6, posted only once 'live' (a real quote
    # matched the price), so the post never promises a price the handler does not give
    fd = pr_.get("forum_dispose") or {}
    dtext = ""
    if fd.get("approved"):
        groups = {}
        for u in inv:
            if str(u.get("grade") or "")[:1] == "C" and u.get("expires_at") and (float(u["expires_at"]) - now) / 3600 >= 3:
                groups.setdefault(u.get("sku"), []).append(u)
        dparts = []
        clr = pr_.get("clear") or {}
        for s_, us in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            # 11-27 21:20 (owner approved): the unit the handler gives first is the one expiring soonest; its price is
            # max(cost x c_any_ratio, list x c_list_min) with 24 h+ left, cost x c_any_ratio under c_short_h hours
            u0 = min(us, key=lambda u: float(u["expires_at"]))
            cost_ = int(u0.get("cost") or 0)
            left_ = (float(u0["expires_at"]) - now) / 3600
            p_ = cost_ * float(clr.get("c_any_ratio", fd.get("ratio", 0.6)))
            if left_ >= float(clr.get("c_short_h", 24)):
                p_ = max(p_, int(u0.get("list_price") or 0) * float(clr.get("c_list_min", 0)))
            price_ = max(10, int(round(p_ / 10)) * 10)
            if price_ >= cost_:
                continue                      # the post says "원가보다 싸게": list only what really is below cost
            end_t = now + left_ * 3600 + 9 * 3600
            dd = time.gmtime(end_t).tm_yday - time.gmtime(now + 9 * 3600).tm_yday
            when = (f"{time.strftime('%H시', time.gmtime(end_t))}까지" if dd == 0 else
                    f"내일 {time.strftime('%H시', time.gmtime(end_t))}까지" if dd == 1 else f"기한 {int(left_ // 24)}일")
            dparts.append(f"{short.get(s_) or short_name(names.get(s_))} {price_:,}원({when})")
            pmap_dispose[s_] = price_
        head_, tail_ = "[yms979 대량 처분] 원가보다 싸게 정리합니다: ", " — C등급, 기한 그대로 안내, 말씀하시면 바로 결제서"
        for i in range(len(dparts), 0, -1):
            cand = head_ + " · ".join(dparts[:i]) + tail_
            if len(cand) <= LIMIT:
                dtext = cand
                break
    # 11-27 21:10 (owner: A/B 주력, "포럼 글도 싹 수정"): the A/B post - our best sellers of the last 24 h held in grade A/B,
    # in order of our sales, each at its cheapest A/B quote of the last hour that is not below cost x1.05 (the posted price
    # is held by the price lock). Names from forum_leaders.short, else aliases display.
    abtext, pmap_ab, mix, pmap_mix, fresh_draft, pmap_fresh = "", {}, "", {}, "", {}
    try:
        db2 = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
        mine = set()
        for (x,) in db2.execute("select data from ledger where kind='supply' and ts>=?", (now - 14 * 86400,)):
            x = json.loads(x)
            if x.get("shop") == cfg.get("name", "yms979"):
                mine.update(x.get("units") or [])
        sold24 = Counter()
        for (x,) in db2.execute("select data from ledger where kind='settle' and ts>=?", (now - 86400,)):
            x = json.loads(x)
            if x.get("unit") in mine and str(x.get("grade") or "")[:1] in ("A", "B"):
                sold24[x.get("sku")] += 1
        db2.close()
        disp = (S.read_json(cfg["dir"] / "state" / "aliases.json", {}) or {}).get("display") or {}
        ucost = {u.get("unit"): float(u.get("cost") or 0) for u in inv}
        aparts, fparts = [], []
        for s_, _n in sold24.most_common(30):
            us = [u for u in inv if u.get("sku") == s_ and str(u.get("grade") or "")[:1] in ("A", "B")
                  and cprice.get(u.get("unit")) and cprice[u["unit"]] >= ucost.get(u["unit"], 0) * 1.05]
            if not us:
                continue
            u = min(us, key=lambda u: cprice[u["unit"]])
            nm = short.get(s_) or disp.get(s_) or short_name(names.get(s_))
            aparts.append(f"{nm} {str(u.get('grade'))[:1]} {cprice[u['unit']]:,}원")
            pmap_ab[s_] = cprice[u["unit"]]
            # 11-27 23:55 draft (owner: "포럼도 싹 고치고"): the freshest A/B unit with its days left, as customers praised
            # honesty about shelf life and thanked us for not pushing short-dated goods
            uf = max(us, key=lambda u: float(u.get("expires_at") or 0))
            lh = (float(uf.get("expires_at") or now) - now) / 3600
            fparts.append((s_, f"{nm} {str(uf.get('grade'))[:1]} {cprice[uf['unit']]:,}원({int(lh // 24)}일)" if lh >= 48
                           else f"{nm} {str(uf.get('grade'))[:1]} {cprice[uf['unit']]:,}원({int(lh)}시간)", cprice[uf["unit"]]))
        for i in range(len(aparts), 0, -1):
            cand = "[yms979 신선 A·B] " + " · ".join(aparts[:i]) + " — 기한 넉넉한 A·B를 먼저 드려요, 말씀하시면 바로 결제서"
            if len(cand) <= LIMIT:
                abtext = cand
                pmap_ab = {k: v for k, v in list(pmap_ab.items())[:i]}
                break
        for i in range(len(fparts), 0, -1):
            cand = ("[yms979 신선한 A·B만] " + " · ".join(p[1] for p in fparts[:i]) +
                    " — 기한 짧은 건 먼저 권하지 않아요. 찾는 게 없으면 다음 입고 때 신선한 걸로 챙겨 드려요")
            if len(cand) <= LIMIT:
                fresh_draft, pmap_fresh = cand, {p[0]: p[2] for p in fparts[:i]}
                break
        # 11-27 22:05 (owner: "잘 안 팔리는 것도 약간씩 섞어서 새로운 유입"): two A/B items held but unsold for 12 h, rotating
        # each build, appended as "이런 것도 있어요"; the best sellers shrink to fit 240 characters. Owner approved 11-27 22:10.
        sold12 = Counter()
        db3 = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
        for (x,) in db3.execute("select data from ledger where kind='settle' and ts>=?", (now - 12 * 3600,)):
            x = json.loads(x)
            if x.get("unit") in mine:
                sold12[x.get("sku")] += 1
        db3.close()
        slow = []
        for s_ in sorted({u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B")}):
            if sold12[s_] or s_ in sold24:
                continue
            us = [u for u in inv if u.get("sku") == s_ and str(u.get("grade") or "")[:1] in ("A", "B")
                  and cprice.get(u.get("unit")) and cprice[u["unit"]] >= ucost.get(u["unit"], 0) * 1.05]
            if us:
                u = min(us, key=lambda u: cprice[u["unit"]])
                slow.append((s_, f"{short.get(s_) or disp.get(s_) or short_name(names.get(s_))} {cprice[u['unit']]:,}원", cprice[u["unit"]]))
        mix, pmap_mix = "", {}
        if slow:
            k0 = int(now // 300) * 2 % len(slow)
            pick = [slow[(k0 + j) % len(slow)] for j in range(min(2, len(slow)))]
            tail = " | 이런 것도 있어요: " + " · ".join(p[1] for p in pick)
            for i in range(len(aparts), 0, -1):
                cand = "[yms979 신선 A·B] " + " · ".join(aparts[:i]) + tail + " — 말씀하시면 바로 결제서"
                if len(cand) <= LIMIT:
                    mix = cand
                    pmap_mix = {**{k: v for k, v in list(pmap_ab.items())[:i]}, **{p[0]: p[2] for p in pick}}
                    break
    except Exception:  # noqa: BLE001
        abtext = ""
    out = {"built_at": int(now), "in_town": len(town), "clear_text": ctext, "leader_text": ltext, "ab_text": abtext, "ab_mix": mix, "fresh_draft": fresh_draft,
           "dispose_text": dtext if fd.get("live") else "", "dispose_draft": dtext,
           # 11-27 18:00 (owner: "다시 올리고 나서 가격을 바꾸자"): the sku -> price each text promises; the sign tool saves
           # the posted one in state/forum_posted.json and the handler never quotes above it for params.forum_price_lock min
           "price_map": {"clear_text": pmap_clear, "leader_text": pmap_leader, "new_text": pmap_new,
                         "combo_text": {**pmap_new, **pmap_clear}, "dispose_text": pmap_dispose,
                         "text": {it["sku"]: it["price"] for it in items}, "ab_text": pmap_ab, "ab_mix": pmap_mix, "fresh_text": pmap_fresh},
           "new_text": ntext, "new_text_draft": draft_new,
           # 11-27 15:20 (owner approved): one post with new items and clearance together, 2 of every 3 slots; the third
           # slot alternates leaders and today's needs
           "combo_text": combo_text(nparts_plain, cparts),
           "rotation": pr_.get("forum_focus_rotation") or ["combo_text", "combo_text", "leader_text", "combo_text", "combo_text", "text"], "due_in_town": sum(1 for n in town if due.get(n)),
           "items": items[:8], "payday": bool(vil.get("payday")), "market_day": bool(vil.get("market_day")), "text": text}
    q = cfg["dir"] / "state" / "forum_focus.json"
    tmp = q.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(q)
    return out


if __name__ == "__main__":
    o = build(S.config())
    print(f"in town {o['in_town']}, due {o['due_in_town']}")
    for it in o["items"]:
        print(f"  {it['due']:3d}  {it['short']:16s} {it['grade']} {it['price']:,}")
    print(f"\n({len(o['text'])}자) {o['text']}")
