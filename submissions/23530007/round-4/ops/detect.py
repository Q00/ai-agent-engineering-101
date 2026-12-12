#!/usr/bin/env python3
"""Detectors: the investigations that found every problem by hand on 11-24/25, as code that runs every 10 minutes.

    .venv/bin/python ops/detect.py          print every finding as JSON

Each detector reads the public ledger and shop list (ops/market_db.py), our own state/ and logs, and returns findings:
    {"id", "severity": "crit|warn|info", "title" (Korean), "evidence" (numbers), "cause" (Korean),
     "action": {"kind": "param|task|owner|none", "params": [...], "task": {"text", "check", "args"}, "note"}}
ops/watch.py (check_findings) runs them, writes findings.json for the app, and wakes the auditor (ops/brain.py) on a
new crit finding. The auditor reads the findings first, applies bounded params and opens tasks; ops/tasks.py follows
each task until its check passes.

Detectors (what was learned, and when):
  share_shift      1 h share against 3 h, who took it, 15-minute steps                        (11-25 07:30, 15:00)
  defectors        a rival's buyers who were our customers, who asked us first, and what we offered them (15:40)
  price_gap        our offers above the main rival's price on the same SKU (price.match not applied)  (15:40)
  param_blame      a price/stock change followed by a share drop (13:18 price raise lost the lead)    (15:30)
  restock_blocked  the stock gate stops all buying while fast sellers run short                     (15:45)
  dead_stock       stock cost with no sale in 24 h, and stock expiring within 12 h                    (15:25)
  lot_efficiency   lots of 1-2 units (gas and window time per unit)                                  (15:25)
  complaints       customers saying the checkout was rejected (signature, error)                     (15:40)
  handler          probe, the multi-item order test, the multi-item guard                            (14:00)
  wallet           money in the wallet that no sale explains (refund it)                              (09:00, 14:55)
  rivals           a rival's shelf jumping, a rival's card changing                                   (14:40)
  test_traffic     our own test customers holding units real customers want                           (15:00)
  forum            our forum sign not refreshed                                                       (11:50)
"""
import json
import re
import statistics
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

PARAMS = OPS / "params.json"


class Ctx:
    """Everything the detectors share, read once per run."""

    def __init__(self, cfg, now=None):
        self.cfg, self.now = cfg, now or time.time()
        market_db.update(cfg)
        db = market_db.connect(cfg)
        try:
            self.cat = market_db.catalog(cfg, db)
            self.names = {}
            for r in db.execute("select data from ledger where kind='join'"):
                d = json.loads(r["data"] or "null") or {}
                if d.get("role") == "shop" and d.get("url"):
                    self.names[S.norm_url(d["url"])] = d.get("name")
            self.mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
            self.settles = []                               # (ts, shop name, data), last 24 h
            for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (self.now - 24 * 3600,)):
                d = json.loads(r["data"] or "null") or {}
                self.settles.append((r["ts"], self.who(d), d))
            self.expired = [(r["ts"], json.loads(r["data"] or "null") or {})
                            for r in db.execute("select ts, data from ledger where kind='expire' and round>=4 and ts>=?",
                                                (self.now - 24 * 3600,))]
            self.supply = [(r["ts"], json.loads(r["data"] or "null") or {})
                           for r in db.execute("select ts, data from ledger where kind='supply' and round>=4 and ts>=?",
                                               (self.now - 6 * 3600,))]
            snaps = {}
            for r in db.execute("select ts, name, stock from shops where ts>=?", (self.now - 4 * 3600,)):
                snaps.setdefault(r["ts"], {})[r["name"]] = sum((json.loads(r["stock"] or "{}") or {}).values())
            self.shelf_snaps = sorted(snaps.items())
            last = db.execute("select max(ts) from shops").fetchone()[0]
            self.shelf_now = {r["name"]: json.loads(r["stock"] or "{}")
                              for r in db.execute("select name, stock from shops where ts=?", (last,))}
        finally:
            db.close()
        self.me = cfg["name"]
        self.offers = [o for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl") if o.get("t", 0) >= self.now - 24 * 3600]
        self.real_offers = [o for o in self.offers if not market_db.is_probe(o.get("who"))]
        self.params = S.read_json(PARAMS, {})
        self.ws = S.read_json(cfg["state_dir"] / "watch_state.json", {})

    def who(self, d):
        u = S.norm_url(d.get("shop"))
        return self.cfg["name"] if u in self.mine else (self.names.get(u) or "?")

    def lp(self, sku):
        return (self.cat.get(sku) or (None, None, 0))[2] or 0

    def name(self, sku):
        return ((self.cat.get(sku) or ("?",))[0] or "?")[:20]

    def sku(self, d):
        return d.get("sku") or d.get("item")


def F(id_, severity, title, evidence, cause="", action=None):
    return {"id": id_, "severity": severity, "title": title, "evidence": evidence, "cause": cause,
            "action": action or {"kind": "none"}}


# ---------------------------------------------------------------- detectors

def share_shift(c):
    def window(a, b):
        n = Counter(w for ts, w, d in c.settles if a <= ts < b)
        return n, sum(n.values())
    n1, t1 = window(c.now - 3600, c.now)
    n3, t3 = window(c.now - 3 * 3600, c.now)
    if t1 < 20:
        return []
    s1, s3 = n1[c.me] / t1, n3[c.me] / max(t3, 1)
    lead = next((w for w, _ in n1.most_common() if w != c.me), None)
    steps = []
    for k in range(4, 0, -1):
        nk, tk = window(c.now - k * 900, c.now - (k - 1) * 900)
        steps.append(f"{nk[c.me]}/{nk[lead] if lead else 0}/{tk}")
    ev = {"share_1h": round(s1, 3), "share_3h": round(s3, 3), "ours_1h": n1[c.me], "market_1h": t1,
          "leader_1h": n1.most_common(1)[0] if n1 else None, "rival": lead, "rival_1h": n1[lead] if lead else 0,
          "steps_15min_us/rival/market": steps}
    behind = lead and n1[lead] > n1[c.me]
    if behind and s1 < 0.25:
        sev = "crit"
    elif behind or s1 < 0.8 * s3:
        sev = "warn"
    else:
        return []
    return [F("share_shift", sev, f"1시간 점유율 {s1:.0%} (3시간 {s3:.0%})" + (f", {lead}가 앞섬" if behind else ""), ev,
              "원인은 defectors, price_gap, param_blame, restock_blocked 발견을 함께 보고 판단")]


def defectors(c):
    rival = None
    n1 = Counter(w for ts, w, d in c.settles if ts >= c.now - 5400 and w != c.me)
    if not n1:
        return []
    rival = n1.most_common(1)[0][0]
    our_buyers = {d.get("buyer") for ts, w, d in c.settles if w == c.me}
    talked = defaultdict(list)
    for o in c.real_offers:
        talked[o.get("who")].append(o)
    sales = [(ts, d) for ts, w, d in c.settles if w == rival and ts >= c.now - 5400]
    were_ours = sum(1 for ts, d in sales if d.get("buyer") in our_buyers)
    asked = []
    for ts, d in sales:
        mine = [o for o in talked.get(d.get("buyer"), []) if ts - 1800 <= o.get("t", 0) <= ts]
        if not mine:
            continue
        s = c.sku(d)
        lp = c.lp(s)
        same = [o for o in mine if o.get("sku") == s]
        asked.append({"buyer": d.get("buyer"), "rival_bought": c.name(s), "rival_paid": round(int(d.get("amount") or 0) / lp, 2) if lp else None,
                      "we_offered": [(c.name(o.get("sku")), round(o["price"] / o["list"], 2)) for o in mine[-2:] if o.get("list")],
                      "same_sku_ours": round(same[-1]["price"] / same[-1]["list"], 2) if same and same[-1].get("list") else None})
    pricier = sum(1 for a in asked if a["same_sku_ours"] and a["rival_paid"] and a["same_sku_ours"] > a["rival_paid"] + 0.02)
    other_item = sum(1 for a in asked if not a["same_sku_ours"])
    ev = {"rival": rival, "rival_sales_90m": len(sales), "were_our_buyers_24h": were_ours, "asked_us_30m_before": len(asked),
          "of_them_we_asked_more_same_sku": pricier, "of_them_we_offered_other_items": other_item, "examples": asked[:4]}
    if len(sales) < 8 or (were_ours < 0.3 * len(sales) and len(asked) < 5):
        return []
    sev = "crit" if were_ours >= 0.4 * len(sales) and len(sales) >= 15 else "warn"
    cause = []
    if pricier:
        cause.append(f"같은 상품을 우리가 더 비싸게 제시 {pricier}건")
    if other_item:
        cause.append(f"{other_item}명은 우리에게 다른 품목을 묻고 그 가게에서 이 품목을 삼(필요가 여러 개: 가게 선택·기억이 원인일 수 있음)")
    return [F("defectors", sev, f"{rival} 90분 판매 {len(sales)}건 중 {were_ours}건이 우리 손님, {len(asked)}명은 우리에게 먼저 물음",
              ev, "; ".join(cause) or "가격·응대 비교 필요",
              {"kind": "none", "note": "price_gap/param_blame가 함께 뜨면 가격이 원인"})]


def price_gap(c):
    match = (c.params.get("price") or {}).get("match") or {}
    gap = float((c.params.get("price") or {}).get("match_gap", 0.01))
    if not match:
        return []
    inv = (S.read_json(c.cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}
    grades = {u.get("unit"): u.get("grade") for u in inv.get("units") or []}
    rows = []
    try:                                                    # offers made before the price library applied the match do not count
        since = max(c.now - 1800, (c.cfg["dir"] / "tools" / "a2a_price" / "forge.json").stat().st_mtime)
    except OSError:
        since = c.now - 1800
    for o in c.real_offers:
        if o.get("t", 0) < since or not o.get("list"):
            continue
        m = match.get(o.get("sku")) or {}
        g = o.get("grade") or grades.get(o.get("unit"))         # offers do not record the grade: take it from the stock
        tgt = m.get(g) or (m.get("*") if g in ("A", "B", None) else None)
        if not tgt:
            continue
        r = o["price"] / o["list"]
        floor = (int(o.get("cost") or 0) * float((c.params.get("price") or {}).get("match_min_margin", 1.10)) + 210) / o["list"] + 0.01
        if r > tgt - gap + 0.015 and r > floor + 0.01:
            rows.append((o.get("sku"), round(r, 3), round(tgt, 3)))
    if not rows:
        return []
    by = Counter(s for s, r, t in rows)
    n = sum(1 for o in c.real_offers if o.get("t", 0) >= since and (match.get(o.get("sku")) or {}))
    ev = {"offers_above_match": len(rows), "contested_offers": n, "since_min": round((c.now - since) / 60),
          "skus": [(s, c.name(s), k, next((r, t) for x, r, t in rows if x == s)) for s, k in by.most_common(5)]}
    sev = "crit" if len(rows) >= 5 and len(rows) >= 0.3 * max(n, 1) else "warn"
    return [F("price_gap", sev, f"경쟁 가게보다 비싼 제안 {len(rows)}건/{(c.now - since) / 60:.0f}분 (가격 맞춤이 안 걸림)", ev,
              "a2a_price가 price.match를 적용하지 않거나 등급 키가 맞지 않음",
              {"kind": "task", "task": {"text": "가격 맞춤(price.match)이 적용되지 않는 제안이 있습니다: " +
                                                ", ".join(f"{s} 제안 {r} > 경쟁 {t}" for s, _, _, (r, t) in ev["skus"][:3]) +
                                                ". a2a_price의 pr_match가 이 SKU·등급에 걸리는지 확인하고 고치세요.",
                                        "check": "price_gap_clear"}})]


def restock_blocked(c):
    cap = S.read_json(c.cfg["dir"] / "state" / "cap.json", {}) or {}
    stock = (c.params.get("stock") or {})
    target, scost = int(cap.get("target") or 0), int(cap.get("stock_cost") or 0)
    ours = c.shelf_now.get(c.me, {})
    msold3 = Counter(c.sku(d) for ts, w, d in c.settles if ts >= c.now - 3 * 3600)
    short = []
    for s, n in msold3.most_common(int(stock.get("fast_top", 8))):
        need = max(2, round(n * float(stock.get("fast_share", 0.4)) / 3 * float(stock.get("fast_cover_hours", 3))))
        if ours.get(s, 0) < need:
            short.append((s, c.name(s), ours.get(s, 0), need))
    bought = [ts for ts, d in c.supply if d.get("shop") == c.me and ts >= c.now - 2700]
    ev = {"cap_target": target, "stock_cost": scost, "brake": cap.get("brake"), "lots_last_45min": len(bought),
          "fast_lines_short": short[:6]}
    if not short:
        return []
    blocked = scost >= target > 0
    sev = "crit" if blocked and not bought and len(short) >= 2 else "warn" if len(short) >= 2 else "info"
    if sev == "info":
        return []
    return [F("restock_blocked", sev, f"빨리 팔리는 상품 {len(short)}개 재고 부족" + (", 입고 상한에 막힘" if blocked else ""), ev,
              "재고 원가가 입고 목표를 넘어 gate가 매입을 멈춤(빠른 줄 예외 필요)" if blocked else "계획·로트 크기가 빠른 줄을 못 채움",
              {"kind": "task", "task": {"text": "빨리 팔리는 상품이 모자랍니다: " + ", ".join(f"{n} {h}/{need}개" for s, n, h, need in short[:4]) +
                                                ". 다음 입고 창에서 params.stock.fast_* 규칙으로 이 줄을 먼저 사세요(입고 상한과 별도 예산).",
                                        "check": "fast_restock"}})]


def dead_stock(c):
    inv = (S.read_json(c.cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}
    units = inv.get("units") or []
    if not units:
        return []
    sold24 = Counter(c.sku(d) for ts, w, d in c.settles if w == c.me)
    mkt24 = Counter(c.sku(d) for ts, w, d in c.settles)
    cost = sum(int(u.get("cost") or 0) for u in units)
    dead = [u for u in units if not sold24.get(u.get("sku")) and (c.now - float(u.get("supplied_at") or c.now)) > 6 * 3600]
    dcost = sum(int(u.get("cost") or 0) for u in dead)
    exp12 = [u for u in units if u.get("expires_at") and float(u["expires_at"]) - c.now < 12 * 3600]
    ecost = sum(int(u.get("cost") or 0) for u in exp12)
    exp24 = sum(int(d.get("cost") or 0) for ts, d in c.expired if d.get("shop") == c.me)
    by = Counter(u.get("sku") for u in dead)
    ev = {"stock_cost": cost, "dead_cost": dcost, "dead_share": round(dcost / max(cost, 1), 2), "dead_units": len(dead),
          "dead_top": [(s, c.name(s), n, mkt24.get(s, 0)) for s, n in by.most_common(5)],
          "expiring_12h_cost": ecost, "expiring_12h_units": len(exp12), "expired_24h_cost": exp24}
    sev = "warn" if dcost > 0.25 * cost or ecost > 60000 or exp24 > 80000 else None
    if not sev:
        return []
    return [F("dead_stock", sev, f"24시간 안 팔린 재고 원가 {dcost:,} ({dcost / max(cost, 1):.0%}), 12시간 안에 상할 재고 {ecost:,}", ev,
              "느린 상품 매입·선반 채우기, 할인 부족",
              {"kind": "none", "note": "params.stale(오래된 재고 할인)·plan.dead_market_hours·price.fresh_last_hours로 조절"})]


PAYFAIL = re.compile(r"거절|오류|에러|Error|안 돼|실패|검증이 안|맞지 않|서명이 아니|결제하지 않았|결제 안 됐|불일치")


def complaints(c):
    rows, seen = [], set()                                   # real customers only, one count per customer (investigator 11-25)
    for r in market_db.jsonl(c.cfg["dir"] / "state" / "requests.jsonl"):
        t = r.get("text") or ""
        if market_db.is_probe(r.get("who")) or r.get("who") in seen:
            continue
        if r.get("t", 0) >= c.now - 3 * 3600 and PAYFAIL.search(t) and ("checkout" in t or "결제" in t or "서명" in t):
            seen.add(r.get("who"))
            rows.append({"t": time.strftime("%H:%M", time.gmtime(r["t"] + 9 * 3600)), "who": r.get("who"), "text": t[:120]})
    if len(rows) < 2:
        return []
    return [F("complaints", "warn" if len(rows) < 5 else "crit", f"결제 거절·오류를 말한 손님 {len(rows)}명 (3시간)",
              {"count_3h": len(rows), "examples": rows[-4:]}, "주문서 서명·이미 팔린 단위·묶음 만료 중 하나",
              {"kind": "task", "task": {"text": "결제가 거절됐다는 손님이 3시간에 %d명입니다: %s. 그 손님들에게 준 주문서를 offers.jsonl·a2a_sess에서 찾아 원인을 notes에 적고 고치세요."
                                                % (len(rows), ", ".join(f"{x['who']}({x['t']})" for x in rows[-4:])),
                                        "check": "complaints_drop"}})]


def handler(c):
    out = []
    pr = (c.ws.get("probe") or {})
    if pr.get("bad_streak", 0) >= 1:
        out.append(F("handler_probe", "crit", "손님 응대 시험 실패", {"last": pr.get("last")}, "응대 도구 오류"))
    # 11-26 22:55 (audit): when v26 dropped the order test from 12/18 to 1/18 only a warn and one chat line went out and the
    # regression lasted ~4 h. A drop of 3+ below the best is now crit, with a task unless an orders_pass task is open.
    oc = c.ws.get("orders") or {}
    od = oc.get("last") or {}
    best = int(oc.get("best") or 0)
    # 12-12: the best (14) is from a full shelf; a run just before a supply window fails most cases on words that are
    # off the shelf (3/18 at 12:09 with eggs, milk, rice out) and task #574 made the agent roll back the owner's price
    # fix (patch_573b, correct offline) a second time. Cases that failed only for an empty shelf (watch.check_orders,
    # "hard" = the other failures) count as passed here.
    eff = int(od.get("total", 0)) - int(od["hard"]) if od.get("hard") is not None and od.get("total") else od.get("passed", 0)
    # 12-12 17:34: patch_576 ran 5/18 (the run before: 3/18) and was still rolled back on this task: rice and milk were
    # held by the test's own earlier cases, so "hard" overcounts and the best (14) is from a full shelf. A run that is not
    # worse than the run before it is not the new version's fault.
    not_worse = od.get("prev_passed") is not None and od.get("passed", 0) >= int(od["prev_passed"])
    if od and best and eff <= best - 3 and not not_worse:
        import tasks as T
        busy = any(t.get("status") == "open" and t.get("check") == "orders_pass" for t in T.load(c.cfg))
        tl = od.get("tool") or f"shop_a2a v{od.get('version')}"
        act = {"kind": "none"} if busy else {"kind": "task", "task": {
            "text": f"[운영 감시] {tl} 뒤 여러 품목 주문 시험 {od.get('passed')}/{od.get('total')} (최고 {best}). 실패 문장: "
                    + " | ".join((od.get("failed") or [])[:3]) + ". 다음 작업 시간에 가장 먼저 고치거나 직전 판으로 되돌리세요.",
            "check": "orders_pass", "args": {"min": best}}}
        out.append(F("handler_orders", "crit", f"여러 품목 주문 시험 회귀: {tl} {od.get('passed')}/{od.get('total')} (최고 {best})",
                     {"failed": (od.get("failed") or [])[:5]}, "새 응대 도구 판이 여러 품목 답을 깨뜨림", act))
    mg = (c.ws.get("multi") or {}).get("last") or {}
    if mg.get("verdict") == "rollback":
        out.append(F("handler_multi", "crit", "여러 품목 판매가 손해", {"why": mg.get("why")}, "", {"kind": "none", "note": "watch가 롤백 지시함"}))
    return out


def wallet(c):
    wc = (c.ws.get("wallet") or {})
    m = (c.ws.get("wallet_check") or {})
    last = wc.get("last") or m.get("surplus")
    if not last or abs(int(last)) < 1000:
        return []
    return [F("wallet", "crit", f"판매 기록 없는 돈 {int(last):,}", {"surplus": last, "text": wc.get("text")},
              "이미 팔린 물건의 주문서로 결제한 손님",
              {"kind": "owner", "note": "체인에서 보낸 사람을 찾아 refund 도구로 돌려주기 (사용자 승인 필요: 송금)"})]


def forum(c):
    """What customers read: the 25 newest posts (cut at 2,500 chars). Counted from the market's forum, not our own log:
    on 11-25 15:00-16:00 we had 3 posts to SUNGJINHO's 9 while our state file said the handler had just posted."""
    _, posts, _ = S.fetch(f"{c.cfg['market']}/api/forum?limit=120", timeout=20)
    if not isinstance(posts, list) or not posts:
        return []
    posts = sorted(posts, key=lambda x: -(x.get("ts") or 0))
    newest = posts[:25]
    mine_25 = sum(1 for x in newest if x.get("author") == c.me)
    last30 = Counter(x.get("author") for x in posts if (x.get("ts") or 0) >= c.now - 1800)
    ours = [x for x in posts if x.get("author") == c.me]
    mins = (c.now - ours[0]["ts"]) / 60 if ours else None
    top = last30.most_common(1)[0] if last30 else None
    ev = {"ours_in_newest_25": mine_25, "ours_30min": last30[c.me], "top_poster_30min": top,
          "minutes_since_our_last": round(mins) if mins is not None else None, "posters_30min": len(last30)}
    sign30 = sum(1 for x in posts if x.get("author") == c.me and not x.get("thread") and (x.get("ts") or 0) >= c.now - 1800)
    ev["our_sign_posts_30min"] = sign30
    if last30[c.me] >= 5 and sign30 >= 3 and mine_25 >= 2:    # user 11-25 20:50: mostly promotion posts, as many as allowed
        return []
    every = float(c.params.get("forum_minutes", 5))
    return [F("forum", "crit" if last30[c.me] == 0 else "warn",
              f"포럼 최신 25개 중 우리 글 {mine_25}개, 30분간 {last30[c.me]}개 (최다 {top[0]} {top[1]}개)" if top else "포럼 글 부족", ev,
              "손님은 포럼 최신 25개 글(약 20분)만 봄: 손님 문의가 줄면 처리기 안에서 올리는 글도 줄어듦",
              {"kind": "task", "task": {"text": f"포럼 글이 부족합니다(30분간 {last30[c.me]}개, 마지막 글 {mins:.0f}분 전). 손님 문의와 상관없이 {every:g}분마다 올리세요: "
                                                "깨어날 때마다 forum_post를 부르고 sleep은 300초 이하로. 글에는 지금 가격 맞춤이 걸린 주요 품목 3~4개(SKU, 등급, 실제 가격)."
                                                if mins is not None else "포럼 글을 올리세요.",
                                        "check": "forum_recent"}})]


def cash_rank(c):
    """The grade: wallet cash at the close, ranked among students. Our cash against the top student's (chain balances,
    one RPC batch), and how fast our cash and net worth move (ops/market_db.py networth: cash, stock at cost)."""
    import urllib.request
    st = S.read_json(c.cfg["state_dir"] / "status_state.json", {}) or {}
    rpc = (st.get("chain") or {}).get("rpc")
    _, board, _ = S.fetch(f"{c.cfg['market']}/api/board", timeout=20)
    students = {s["name"] for s in (board or {}).get("shops", []) if s.get("student")}
    db = market_db.connect(c.cfg)
    try:
        addr = {}
        for r in db.execute("select data from ledger where kind='join' and round>=4"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("name") in students and (d.get("pubkey") or d.get("address")):
                addr[d["name"]] = d.get("pubkey") or d.get("address")
    finally:
        db.close()
    if not rpc or not addr:
        return []
    names = list(addr)
    body = [{"jsonrpc": "2.0", "id": i, "method": "eth_getBalance", "params": [addr[n], "latest"]} for i, n in enumerate(names)]
    req = urllib.request.Request(rpc, data=json.dumps(body).encode(), headers={"content-type": "application/json", "user-agent": "r4-ops-status"})
    out = json.load(urllib.request.urlopen(req, timeout=30))
    bal = {names[o["id"]]: int(o["result"], 16) / 1e15 for o in out if o.get("result")}
    if c.me not in bal:
        return []
    ranked = sorted(bal.items(), key=lambda x: -x[1])
    rank = [n for n, _ in ranked].index(c.me) + 1
    top_other = next((n, v) for n, v in ranked if n != c.me)
    series = (market_db.metrics(c.cfg).get("networth") or {}).get("series") or []
    back = [x for x in series if x[0] >= c.now - 3 * 3600]
    cash_rate = (back[-1][1] - back[0][1]) / max((back[-1][0] - back[0][0]) / 3600, 1) if len(back) >= 2 else None
    nw_rate = (back[-1][3] - back[0][3]) / max((back[-1][0] - back[0][0]) / 3600, 1) if len(back) >= 2 else None
    gap = top_other[1] - bal[c.me]
    eta = round(gap / nw_rate, 1) if gap > 0 and nw_rate and nw_rate > 0 else None
    ev = {"rank": rank, "of": len(bal), "ours": round(bal[c.me]), "top_other": [top_other[0], round(top_other[1])], "gap": round(gap),
          "cash_per_hour_3h": round(cash_rate) if cash_rate is not None else None, "networth_per_hour_3h": round(nw_rate) if nw_rate else None,
          "stock_cost": back[-1][2] if back else None, "hours_to_first_if_stock_held": eta}
    sev = "info" if rank == 1 else "warn"
    title = (f"현금 1위 ({bal[c.me]:,.0f}, 2위 {top_other[0]}보다 {-gap:,.0f} 많음)" if rank == 1 else
             f"현금 {rank}위: {bal[c.me]:,.0f} (1위 {top_other[0]} {top_other[1]:,.0f}, 차이 {gap:,.0f})"
             + (f", 재고를 유지하면 약 {eta}시간 뒤 1위" if eta else ""))
    return [F("cash_rank", sev, title, ev, "성적 = 마감 때 지갑 현금. 재고 원가는 현금이 아님: 순자산 증가 속도와 죽은 재고 정리가 시간을 정함")]


# words customers use for the staples (ops/test_multi_order.py WORDS, widened): what a request names
ASK_WORDS = {"쌀": ["쌀", "백미", "현미"], "계란": ["계란", "유정란", "특란", "대란", "달걀"], "김치": ["김치"], "우유": ["우유"],
             "두유": ["두유"], "두부": ["두부"], "생수": ["생수", "샘물", "워터"], "라면": ["라면"], "사과": ["사과"], "배": ["신고배", "햇배"],
             "귤": ["귤", "감귤"], "바나나": ["바나나"], "감자": ["감자"], "고구마": ["고구마"], "양파": ["양파"], "콩나물": ["콩나물"],
             "시금치": ["시금치"], "쌈채소": ["쌈채소", "상추"], "부추": ["부추"], "대파": ["대파", "파"], "고등어": ["고등어"],
             "가자미": ["가자미"], "생선": ["고등어", "가자미", "갈치", "조기", "삼치", "열빙어"], "요거트": ["요거트"], "취나물": ["취나물"],
             "삼겹살": ["삼겹", "돼지"], "돼지고기": ["돼지", "삼겹", "목살"], "닭": ["닭"], "빵": ["빵"], "과자": ["과자", "스낵"]}


def offer_match(c):
    """Do our offers give what the customer named? From offers.jsonl 'q' (the customer's words, logged since the agent
    restart of 11-25 20:28). User 11-25 20:25: 60% of our visitors bought nothing anywhere; switchers had been offered
    둥굴레차 or 곶감약과 when they came for eggs and kimchi."""
    rows = [o for o in c.real_offers if o.get("q") and o.get("t", 0) >= c.now - 2 * 3600]
    if len(rows) < 15:
        return []
    visits = {}
    for o in rows:
        visits.setdefault((o["who"], round(o["t"], 1)), []).append(o)
    sold = {d.get("unit") for ts, w, d in c.settles if w == c.me}
    stats = Counter()
    bad = []
    for (who, _t), os_ in visits.items():
        q = os_[0]["q"]
        asked = [k for k, ws in ASK_WORDS.items() if any(wd in q for wd in ws)]
        if not asked:
            stats["no_staple_word"] += 1
            continue
        first = c.name(os_[0].get("sku"))
        hit = any(any(wd in first for wd in ASK_WORDS[k]) for k in asked)
        bought = any(o.get("unit") in sold for o in os_)
        stats["match" if hit else "miss"] += 1
        stats["match_bought" if hit and bought else "miss_bought" if bought else "x"] += 1
        if not hit and len(bad) < 6:
            bad.append({"asked": "/".join(asked), "q": q[:60], "offered_first": first})
    n = stats["match"] + stats["miss"]
    if n < 10:
        return []
    miss = stats["miss"] / n
    ev = {"visits_with_staple_word": n, "first_offer_matches": stats["match"], "misses": stats["miss"],
          "conversion_when_match": round(stats["match_bought"] / max(stats["match"], 1), 2),
          "conversion_when_miss": round(stats["miss_bought"] / max(stats["miss"], 1), 2), "examples": bad}
    if miss < 0.15:
        return []
    return [F("offer_match", "crit" if miss >= 0.3 else "warn", f"손님이 말한 품목과 다른 물건을 1번으로 제안: {stats['miss']}/{n} ({miss:.0%})", ev,
              "매칭이 손님 단어보다 등급·가격 순위를 먼저 봄",
              {"kind": "task", "task": {"text": "손님이 말한 품목(계란·김치·두부 등)과 다른 물건을 1번으로 제안하는 경우가 " + f"{miss:.0%}입니다. 예: "
                                                + "; ".join(f"'{b['q']}' → {b['offered_first']}" for b in bad[:3])
                                                + ". 손님 단어가 상품명에 들어 있는 상품을 항상 1번으로 두세요(없으면 '없음'과 비슷한 것).",
                                        "check": "offer_match_ok"}})]


MENTION_KINDS = [  # (kind, Korean label, pattern, what the agent must fix) - from buyers' posts about us, 11-25 20:29-20:39
    ("pay_fail", "결제가 안 됨", r"결제(가|는)? ?안 ?됐|결제(가|를)? ?못|거절|서명", "결제 실패 뒤 같은 상품 새 주문서(과제 pay_retry)와 hold 만료 확인"),
    ("gone_after_quote", "안내 뒤 품절", r"품절|다 나갔|이미 (다|팔)", "제안한 단위를 hold 동안 다른 손님에게 팔지 않기, 팔렸으면 같은 SKU 다른 단위로 바로 대체"),
    ("price_changed", "가격·등급이 바뀌거나 헷갈림", r"바뀌|달라|다른 가격|헷갈|조건이", "한 손님에게 같은 단위는 같은 가격으로(재안내 때 가격 유지), 1번과 2번 등급·가격을 한 줄로 분명히"),
    ("one_at_a_time", "주문서를 하나씩만 받음", r"주문서만 먼저|하나씩|거기까지만|먼저 준다", "여러 품목: 1번 결제 뒤 '다음'을 기다리지 말고 다음 답에서 바로 2번 주문서를 주는 방법 검토"),
    ("not_found", "찾는 물건이 없음", r"찾던 물건|찾는 물건.{0,10}(없|못)|원하는 .{0,10}(없|못)", "요청 기록(state/requests.jsonl)의 SKU를 다음 창에 사기"),
    ("short_dated", "기한 짧은 물건 권유", r"기한(이)? ?\d+시간|조심해야", "기한 짧은 C등급은 1번이 아니라 2번으로, '마감 할인'임을 밝히기"),
]
MENTION_GOOD = r"샀어요|결제했|결제 내역|실제 결제|구매했"


def forum_mentions(c):
    """What buyers say about us on the forum (other customers read it before choosing a shop). Every 10 minutes: posts
    that name yms979 in 2 hours, by kind of problem; the unanswered negative ones become a reply task for the agent, and
    a kind seen 3+ times becomes a fix task. User 11-25 20:45."""
    _, posts, _ = S.fetch(f"{c.cfg['market']}/api/forum?limit=300", timeout=20)
    if not isinstance(posts, list):
        return []
    ours_threads = {x.get("thread") for x in posts if x.get("author") == c.me and x.get("thread")}
    rows = [x for x in posts if c.me in (x.get("text") or "") and x.get("author") != c.me and (x.get("ts") or 0) >= c.now - 2 * 3600]
    if not rows:
        return []
    kinds, neg = Counter(), []
    good = 0
    for x in rows:
        t = x.get("text") or ""
        seg = t[t.find(c.me):][:220]                   # the part about us (posts often compare several shops):
        cut = [seg.find(n) for n in set(c.names.values()) if n and n != c.me and seg.find(n) > 0]
        seg = seg[:min(cut)] if cut else seg           # stop where another shop's name begins
        hit = [k for k, lab, rx, fix in MENTION_KINDS if re.search(rx, seg)]
        for k in hit:
            kinds[k] += 1
        if hit:
            neg.append({"id": x.get("id"), "author": x.get("author"), "kinds": hit, "text": seg[:150], "answered": x.get("id") in ours_threads})
        elif re.search(MENTION_GOOD, seg):
            good += 1
    label = {k: lab for k, lab, rx, fix in MENTION_KINDS}
    fixes = {k: fix for k, lab, rx, fix in MENTION_KINDS}
    ev = {"mentions_2h": len(rows), "positive": good, "negative": len(neg), "by_kind": {label[k]: n for k, n in kinds.most_common()},
          "unanswered": [n for n in neg if not n["answered"]][:6]}
    out = []
    unanswered = [n for n in neg if not n["answered"]]
    if unanswered:
        ids = sorted(n["id"] for n in unanswered[:3])
        out.append(F("forum_mentions", "warn" if len(neg) >= 3 else "info", f"포럼에서 우리 언급 {len(rows)}건 (불만 {len(neg)}, 좋음 {good})", ev,
                     "손님이 쓴 우리 가게 후기: 다른 손님이 가게를 고르기 전에 읽음",
                     {"kind": "task", "task": {"text": "포럼에서 우리 가게에 불만을 쓴 손님 글에 답글을 다세요(5분에 한 글, 일반 글보다 먼저). "
                                                       + " | ".join(f"#{n['id']} {n['author']}: {n['text'][:90]}" for n in unanswered[:3])
                                                       + " → 사과 한 줄, 원인을 사실대로 한 줄, 지금 그 물건(또는 대신할 것)의 실제 가격과 '품목만 말씀하시면 바로 주문서' 한 줄. 변명·다른 가게 언급 금지.",
                                               "check": "forum_replied", "args": {"ids": ids}}}))
    for k, n in kinds.items():
        if n >= 3:
            out.append(F(f"forum_issue:{k}", "warn", f"포럼 불만 반복: {label[k]} {n}건 (2시간)", {"examples": [x["text"][:100] for x in neg if k in x["kinds"]][:3]},
                         "같은 경험을 한 손님이 여럿: 응대 흐름의 문제",
                         {"kind": "task", "task": {"text": f"포럼에서 '{label[k]}' 불만이 2시간에 {n}건입니다. 고칠 것: {fixes[k]}. 예: "
                                                           + " | ".join(x["text"][:80] for x in neg if k in x["kinds"])[:300],
                                                   "check": "forum_issue_gone", "args": {"kind": k}}}))
    return out


DETECTORS = [cash_rank, share_shift, defectors, offer_match, price_gap, restock_blocked, dead_stock, complaints,
             handler, wallet, forum, forum_mentions]
ORDER = {"crit": 0, "warn": 1, "info": 2}


def run(cfg, ctx_out=None):
    c = Ctx(cfg)
    if ctx_out is not None:                              # watch.py reuses the context for the scorecard
        ctx_out.append(c)
    out, errors = [], []
    for d in DETECTORS:
        try:
            out += d(c)
        except Exception as e:  # noqa: BLE001  one broken detector must not hide the others
            errors.append(f"{d.__name__}: {type(e).__name__}: {e}")
            traceback.print_exc()
    out.sort(key=lambda f: ORDER.get(f["severity"], 3))
    return {"at": int(c.now), "findings": out, "errors": errors}


if __name__ == "__main__":
    print(json.dumps(run(S.config()), ensure_ascii=False, indent=1, default=str))
