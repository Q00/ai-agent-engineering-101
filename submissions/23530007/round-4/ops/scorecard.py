#!/usr/bin/env python3
"""The goals, measured every 10 minutes: what "cash first with ample stock and the share lead" means in numbers.

    .venv/bin/python ops/scorecard.py      print the scorecard (computes the detectors' context once)

User 11-25 16:45: be first in CASH (the grade) by a wide margin, keep the stock ample, keep it that way. Each goal has
a value, a target (params.goals, set by the user; no role may change them: they are not in brain.BOUNDS), whether it
is met, how long it has been missed, and the role that owns it. ops/watch.py (check_findings) writes scorecard.json;
a goal missed for GOAL_GRACE wakes its owner (auditor: tactics, strategist: direction) and alerts the owner (person);
every role reads the scorecard before anything else; the app shows it first.
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

GOAL_GRACE = 1800          # seconds a goal may be missed before its owner is woken

DEFAULT_GOALS = {
    "cash_rank": 1,                 # our wallet cash among students (the grade)
    "cash_lead_target": 1000000,    # how far ahead of the next student we want to be
    "cash_trend_min": 0,            # cash per hour over 3 h while stock is at or over the ceiling
    "share_lead": True,             # 1 h deals at least the top rival's
    "share_3h_min": 0.35,
    "shelf_vs_target_min": 0.95,    # units on the shelf / shelf target
    "stock_over_ceiling_max": 1.15, # stock cost / stock.ceiling
    "spoil_share_max": 0.03,        # expired cost 24 h / cost of goods sold 24 h
    "dead_share_max": 0.20,         # stock cost with no sale in 24 h / stock cost
    "forum_in_25_min": 3,           # our posts among the 25 newest
    "orders_pass_min": 16,          # multi-item order test cases passed (of 18)
    "complaints_3h_max": 2,
    "llm_pace_max": 1.3,            # LLM $/h over the last 3 h / what the budget allows to the expected close
}


def goals(params):
    g = dict(DEFAULT_GOALS)
    g.update(params.get("goals") or {})
    return g


def build(c, findings, prev=None):
    """c: detect.Ctx; findings: this round's findings. Returns {"at", "items": [...], "met", "total"}."""
    now = c.now
    params = c.params
    G = goals(params)
    fx = {f["id"]: f for f in findings}
    items = []

    def add(key, label, value, target, ok, owner, note=""):
        items.append({"key": key, "label": label, "value": value, "target": target, "ok": bool(ok), "owner": owner, "note": note})

    cr = (fx.get("cash_rank") or {}).get("evidence") or {}
    if cr:
        lead = -cr.get("gap", 0)
        add("cash_rank", "현금 순위 (성적)", f"{cr.get('rank')}위/{cr.get('of')} · {cr.get('ours'):,}", f"{G['cash_rank']}위",
            cr.get("rank") == G["cash_rank"], "strategist",
            f"1위와 {cr.get('gap'):,} 차이" if lead < 0 else f"2위보다 {lead:,} 앞섬")
        add("cash_lead", "현금 차이 (2위 대비)", lead, G["cash_lead_target"], lead >= G["cash_lead_target"], "strategist",
            f"재고 유지 시 1위까지 {cr.get('hours_to_first_if_stock_held')}시간" if lead < 0 else "")
        series = (market_db.metrics(c.cfg).get("networth") or {}).get("series") or []
        scost = series[-1][2] if series else 0
        # 11-29 19:40 owner "C는 없는걸로 다뤄줘": the stock ceiling counts A/B units only (C stays on sale and runs off)
        try:
            _u = ((S.read_json(c.cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
            if _u:
                scost = sum(int(x.get("cost") or 0) for x in _u if str(x.get("grade") or "")[:1] in ("A", "B"))
        except Exception:  # noqa: BLE001
            pass
        ceil = float((params.get("stock") or {}).get("ceiling") or 1)
        cph = cr.get("cash_per_hour_3h")
        if cph is not None:
            nph = cr.get("networth_per_hour_3h") or 0           # user 11-25 21:05: credits AND net worth must both rise
            add("cash_trend", "현금과 순자산 둘 다 증가 (3시간)", f"현금 {cph:,}/h · 순자산 {nph:,}/h", "둘 다 > 0",
                cph > G["cash_trend_min"] and nph > 0, "auditor", "창당 매입 ≤ 지난 20분 판 원가 (stock.window_budget)")
        add("stock_cost", "재고 원가 / 상한", round(scost / ceil, 2), f"<= {G['stock_over_ceiling_max']}",
            scost / ceil <= G["stock_over_ceiling_max"], "auditor", f"{scost:,} / {ceil:,.0f}")

    n1 = Counter(w for ts, w, d in c.settles if ts >= now - 3600)
    rival = next(((w, n) for w, n in n1.most_common() if w != c.me), (None, 0))
    add("share_lead", "1시간 거래 (우리 vs 1위 경쟁)", f"{n1[c.me]} vs {rival[1]}", "우리 >= 경쟁", n1[c.me] >= rival[1], "auditor",
        str(rival[0] or ""))
    n3 = Counter(w for ts, w, d in c.settles if ts >= now - 3 * 3600)
    s3 = n3[c.me] / max(sum(n3.values()), 1)
    add("share_3h", "3시간 점유율", round(s3, 3), f">= {G['share_3h_min']}", s3 >= G["share_3h_min"], "strategist")

    sh = params.get("shelf") or {}
    units = {k: sum(v.values()) for k, v in c.shelf_now.items()}
    rivals = sorted((v for k, v in units.items() if k != c.me), reverse=True)
    target = min(int(sh.get("max_units", 320)), max(int(sh.get("min_units", 160)), int(float(sh.get("rival_ratio", 0.6)) * (rivals[0] if rivals else 0))))
    ours = units.get(c.me, 0)
    add("shelf", "진열 개수 / 목표", f"{ours}/{target}", f">= {G['shelf_vs_target_min']:.0%}", ours >= G["shelf_vs_target_min"] * target, "auditor")

    cost_of = {o.get("unit"): int(o.get("cost") or 0) for o in c.offers}
    sold_cost = sum(cost_of.get(d.get("unit"), 0) for ts, w, d in c.settles if w == c.me)
    spoiled = sum(int(d.get("cost") or 0) for ts, d in c.expired if d.get("shop") == c.me)
    sp = spoiled / max(sold_cost, 1)
    add("spoil", "폐기 / 판 원가 (24시간)", round(sp, 3), f"<= {G['spoil_share_max']}", sp <= G["spoil_share_max"], "auditor", f"{spoiled:,} / {sold_cost:,}")
    # owner 12-01 16:20 "재고 원가가 중요한게 아니고 회전율인거같은데": board rank follows turnover (rank corr .78 over 23
    # ranked shops: cost of goods sold in 24 h / cost of every unit held, C included). Top-5 shops 1.4-9.0, ours 2.0.
    try:
        held_all = sum(int(u.get("cost") or 0) for u in (((S.read_json(c.cfg["dir"] / "state" / "a2a_inv.json", {}) or {})
                                                          .get("inv") or {}).get("units") or []))
        sold24 = sum(cost_of.get(d.get("unit"), 0) for ts, w, d in c.settles if w == c.me and ts >= now - 86400)
        to = round(sold24 / held_all, 2) if held_all else None
        if to is not None:
            add("turnover", "회전율 (24시간 판 원가 / 가진 재고 원가, C 포함)", to, f">= {G.get('turnover_min', 3.0)}",
                to >= float(G.get("turnover_min", 3.0)), "operator", f"{sold24:,} / {held_all:,}")
    except Exception:  # noqa: BLE001
        pass
    # owner 12-01 19:32 "A와 B만 사도록 해줘봐. C는 손해만 나잖아": units that were already grade C when we bought them, in
    # the last 24 h and not before the rule's start (plan.no_c_since). Food: under 45% of the shelf life left when the lot
    # was handed over (public ledger + the unit's expiry); goods: the certificate's grade (units still in stock).
    try:
        import tasks
        since = max(now - 86400, float((params.get("plan") or {}).get("no_c_since") or 0))
        rows = tasks.bought_fresh(c.cfg, since)
        c_food = sum(1 for sku, share, bar in rows if share < 0.45)
        c_goods = sum(1 for u in (((S.read_json(c.cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or [])
                      if u.get("kind") == "goods" and (u.get("supplied_at") or 0) >= since
                      and (((u.get("cert") or {}).get("cert") or {}).get("grade")) == "C")
        add("c_bought", "C로 산 물건 (24시간, A·B만 매입 규칙)", c_food + c_goods, "0", c_food + c_goods == 0, "operator",
            f"식품 {len(rows)}개 중 C {c_food}, 가전·가구 C {c_goods}")
    except Exception:  # noqa: BLE001
        pass
    # owner 12-01 20:17 "고객들의 평가가 있대. 사람마다 가게에 대한 긍정, 부정 인식이 있대 ... 친절하게 하고, 기분 좋게 해":
    # the feeling each household's last visit left about a shop (its own word, good or bad), as /api/village shows it
    # (ops/market_db.py feelings table). Our good share over 24 h and our place among shops with 5+ feelings.
    try:
        fv = market_db.feeling_view(c.cfg, 24)
        o = fv["ours"]
        if o["n"]:
            lead = fv["ranked"][0] if fv["ranked"] else None
            add("feeling", "손님 감정: 좋은 느낌 비율 (24시간)", f"{o['share']:.0%} ({o['good']}/{o['n']}) · {o['rank'] or '-'}위/{o['of']}",
                f">= {G.get('feeling_good_min', 0.75):.0%}", o["share"] >= float(G.get("feeling_good_min", 0.75)), "operator",
                (f"1위 {lead} {fv['shops'][lead]['share']:.0%}" if lead else "") + " · 나쁜 말: "
                + ", ".join(w[1:] for w, n in o["words"] if w.startswith("-"))[:60])
    except Exception:  # noqa: BLE001
        pass
    # 12-01: customers who told us the checkout was refused as "not signed by the shop" (their model mis-copies the long
    # checkout string into buy), over the customers who wrote to us, last 3 h. 24 h before the fix: 142 of 417 (34%).
    try:
        import re as _re
        sig_, who_ = set(), set()
        for x in market_db.jsonl(c.cfg["dir"] / "state" / "replies.jsonl")[-3000:]:
            if (x.get("t") or 0) < now - 3 * 3600 or market_db.is_probe(x.get("who")) or str(x.get("who") or "").startswith("주문시험"):
                continue
            who_.add(x.get("who"))
            q_ = str(x.get("q") or "")
            if "서명" in q_ and _re.search(r"거절|안\s*됐|되지\s*않|검증|맞지\s*않|다시\s*(발급|보내)|유효한", q_):
                sig_.add(x.get("who"))
        if who_:
            rate = len(sig_) / len(who_)
            add("sig_fail", "결제서 거절을 알린 손님 비율 (3시간)", f"{rate:.0%} ({len(sig_)}/{len(who_)})", f"<= {G.get('sig_fail_max', 0.10):.0%}",
                rate <= float(G.get("sig_fail_max", 0.10)), "operator", "손님이 긴 결제서 문자열을 옮겨 적다 깨짐 (과제 #446)")
    except Exception:  # noqa: BLE001
        pass
    ds = ((fx.get("dead_stock") or {}).get("evidence") or {}).get("dead_share", 0)
    add("dead", "24시간 안 팔린 재고 비율", ds, f"<= {G['dead_share_max']}", ds <= G["dead_share_max"], "auditor")

    _, posts, _ = S.fetch(f"{c.cfg['market']}/api/forum?limit=60", timeout=20)
    if isinstance(posts, list) and posts:
        mine25 = sum(1 for x in sorted(posts, key=lambda x: -(x.get("ts") or 0))[:25] if x.get("author") == c.me)
        add("forum", "포럼 최신 25개 중 우리 글", mine25, f">= {G['forum_in_25_min']}", mine25 >= G["forum_in_25_min"], "tasks")
    od = (c.ws.get("orders") or {}).get("last") or {}
    if od:
        add("orders", "여러 품목 주문 시험", f"{od.get('passed')}/{od.get('total')} (v{od.get('version')})", f">= {G['orders_pass_min']}",
            od.get("passed", 0) >= G["orders_pass_min"], "tasks")
    pr = (c.ws.get("probe") or {})
    add("probe", "손님 응대 시험", "정상" if not pr.get("bad_streak") else "실패", "정상", not pr.get("bad_streak"), "tasks")
    cm = ((fx.get("complaints") or {}).get("evidence") or {}).get("count_3h", 0)
    add("complaints", "결제 거절 불만 (3시간)", cm, f"<= {G['complaints_3h_max']}", cm <= G["complaints_3h_max"], "tasks")
    sp_ = ((fx.get("system:spend_pace") or {}).get("evidence") or {})
    if sp_:
        pace = sp_["last_3h_per_hour"] / max(sp_["allowed_per_hour"], 0.01)
        add("llm", "LLM 비용 속도 / 예산 허용", round(pace, 2), f"<= {G['llm_pace_max']}", pace <= G["llm_pace_max"], "selfcheck",
            f"${sp_['last_3h_per_hour']}/h vs ${sp_['allowed_per_hour']}/h")
    else:
        add("llm", "LLM 비용 속도 / 예산 허용", "범위 안", f"<= {G['llm_pace_max']}", True, "selfcheck")

    prev_items = {i["key"]: i for i in (prev or {}).get("items", [])}
    for i in items:
        p = prev_items.get(i["key"]) or {}
        i["missed_since"] = None if i["ok"] else (p.get("missed_since") or int(now))
    return {"at": int(now), "items": items, "met": sum(i["ok"] for i in items), "total": len(items)}


if __name__ == "__main__":
    import detect
    cfg = S.config()
    c = detect.Ctx(cfg)
    f = []
    for d in detect.DETECTORS:
        try:
            f += d(c)
        except Exception as e:  # noqa: BLE001
            print("detector", d.__name__, e)
    print(json.dumps(build(c, f), ensure_ascii=False, indent=1, default=str))
