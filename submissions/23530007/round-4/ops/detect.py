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


def param_blame(c):
    out = []
    try:
        rows = [json.loads(x) for x in (c.cfg["dir"] / "logs" / "params.jsonl").read_text(encoding="utf-8").splitlines()[-300:] if x.strip()]
    except (OSError, ValueError):
        return []
    def share(a, b):
        n = Counter(w for ts, w, d in c.settles if a <= ts < b)
        t = sum(n.values())
        return (n[c.me] / t, t) if t >= 15 else (None, t)
    for r in rows:
        ts, p = r.get("ts") or 0, str(r.get("path") or "")
        if ts < c.now - 4 * 3600 or ts > c.now - 2400 or not isinstance(r.get("new"), (int, float)) or not isinstance(r.get("old"), (int, float)):
            continue
        up_price = p.startswith("price.") and not p.startswith("price.adj") and r["new"] > r["old"] and "hours" not in p
        less_stock = p in ("stock.ceiling", "stock.multiplier", "shelf.max_units", "shelf.min_units", "plan.qty_max") and r["new"] < r["old"]
        if not (up_price or less_stock):
            continue
        node = c.params
        for k in p.split("."):
            node = node.get(k) if isinstance(node, dict) else None
        if node != r["new"]:                                 # already changed again: nothing to blame now
            continue
        before, tb = share(ts - 3600, ts)
        after, ta = share(ts, min(c.now, ts + 3600))
        if before is None or after is None or after > before - 0.08:
            continue
        out.append(F(f"param_blame:{p}", "warn",
                     f"{r.get('role')}가 {p} {r['old']}→{r['new']} 뒤 점유율 {before:.0%}→{after:.0%}",
                     {"path": p, "old": r["old"], "new": r["new"], "role": r.get("role"), "at": ts,
                      "share_before_1h": round(before, 3), "share_after_1h": round(after, 3), "why_given": str(r.get("why"))[:160]},
                     "변경 직후 점유율이 8%p 넘게 떨어짐 (다른 원인과 함께 판단)",
                     {"kind": "param", "params": [{"path": p, "value": r["old"],
                                                   "why": f"param_blame: 변경 뒤 1시간 점유율 {before:.0%}→{after:.0%}"}]}))
    return out[:3]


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


def lot_efficiency(c):
    lots = [d for ts, d in c.supply if d.get("shop") == c.me]
    if len(lots) < 20:
        return []
    small = sum(1 for d in lots if (len(d.get("units") or []) or int(d.get("qty") or 0)) <= 2)
    if small < 0.5 * len(lots):
        return []
    return [F("lot_efficiency", "info", f"6시간 로트 {len(lots)}개 중 {small}개가 1~2개짜리", {"lots_6h": len(lots), "small": small},
              "로트마다 가스 약 205와 입고 창 10초", {"kind": "param", "params": [{"path": "plan.min_lot_units", "value": 3,
                                                                                 "why": f"1~2개 로트 {small}/{len(lots)}"}]})]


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
    od = (c.ws.get("orders") or {}).get("last") or {}
    if od and od.get("passed", 0) < od.get("total", 0):
        out.append(F("handler_orders", "info", f"여러 품목 주문 시험 v{od.get('version')} {od.get('passed')}/{od.get('total')}",
                     {"failed": od.get("failed")[:5] if od.get("failed") else []}, "",
                     {"kind": "task", "task": {"text": "여러 품목 주문 시험 실패 문장: " + " | ".join((od.get("failed") or [])[:4]),
                                               "check": "orders_pass", "args": {"min": od.get("total")}}}))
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


def rivals(c):
    out = []
    if len(c.shelf_snaps) >= 2:
        then = next((s for ts, s in c.shelf_snaps if ts >= c.now - 3 * 3600), c.shelf_snaps[0][1])
        now = c.shelf_snaps[-1][1]
        for name, u in now.items():
            if name == c.me:
                continue
            u0 = then.get(name, 0)
            if u >= 150 and u >= 1.5 * max(u0, 1) and u - u0 >= 80:
                out.append(F(f"rival_shelf:{name}", "info", f"{name} 진열 {u0}→{u}개 (3시간)", {"before": u0, "now": u},
                             "진열 수는 손님이 가게를 고르는 기준", {"kind": "none", "note": "shelf.rival_ratio가 목표를 따라 올림"}))
    try:
        _, board, _ = S.fetch(f"{c.cfg['market']}/api/board", timeout=20)
        cards = {s["name"]: (s.get("card") or {}).get("description", "") for s in (board or {}).get("shops", []) if s.get("name") != c.me}
    except Exception:
        cards = {}
    st = S.read_json(c.cfg["state_dir"] / "rival_cards.json", {}) or {}
    top = [w for w, _ in Counter(w for ts, w, d in c.settles if ts >= c.now - 3 * 3600 and w != c.me).most_common(3)]
    for name in top:
        if name in cards and st.get(name) and st[name] != cards[name]:
            out.append(F(f"rival_card:{name}", "info", f"{name} 소개 문구 바뀜", {"now": cards[name][:200], "before": st[name][:200]},
                         "", {"kind": "none"}))
    if cards:
        S.write_json_atomic(c.cfg["state_dir"] / "rival_cards.json", {k: cards[k] for k in cards})
    return out


def test_traffic(c):
    n = sum(1 for o in c.offers if o.get("t", 0) >= c.now - 3600 and market_db.is_probe(o.get("who")))
    holds = S.read_json(c.cfg["dir"] / "state" / "a2a_holds.json", {}) or {}
    held = sum(1 for h in holds.values() if isinstance(h, dict) and market_db.is_probe(h.get("who")) and float(h.get("until") or 0) > c.now)
    if n < 15 and held < 5:
        return []
    return [F("test_traffic", "warn", f"시험 손님 제안 {n}건/1시간, 지금 묶인 단위 {held}개", {"offers_1h": n, "held_now": held},
              "시험이 실제 손님 몫을 묶음", {"kind": "task", "task": {"text": "시험 손님(운영점검/점검손님/주문시험/시뮬손님)에게는 단위를 묶지 마세요(hold 0초).",
                                                                 "check": "probe_holds_zero"}})]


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
    if last30[c.me] >= 3 and mine_25 >= 2:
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


DETECTORS = [cash_rank, share_shift, defectors, price_gap, param_blame, restock_blocked, dead_stock, lot_efficiency, complaints,
             handler, wallet, rivals, test_traffic, forum]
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
