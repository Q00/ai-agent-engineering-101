#!/usr/bin/env python3
"""Checks on the operating system itself (not the market): the failures of 11-25 that no detector of the shop saw.

    .venv/bin/python ops/selfcheck.py        print the findings as JSON (no changes)

What went wrong on 11-25 and is checked here, every 10 minutes from ops/watch.py (check_selfcheck):
  pinned        a role changed a setting the user fixed (forum_minutes 5 -> 15 at 14:52 "for the LLM budget", although
                forum posts cost no model call): put back at once, logged, and the role told why
  price_raise   a role raised a price level while the 1-hour share was falling (13:18/13:50 raise lost the lead): put back
  heavy_stuck   the agent held on the heavy model for hours by standing alarms (16 h, about $5/h on 11-25)
  spend_pace    LLM spend per hour against what the round budget allows for the days left
  stale         a loop that should run (detectors, tasks, pricer, card, auditor, strategist, reviewer) has not
  tug           two roles moving the same setting back and forth within 6 hours
  assumption    a number in a formula far from what the data shows (stock.fast_share against our real share)
  own_records   a check of ours that reads the agent's own record when the market shows something else (forum sign)
Each finding has the same shape as ops/detect.py ("system:" ids), so the auditor, the reviewer and the app see them.
"""
import json
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

PARAMS = OPS / "params.json"
# settings the user decided: a role may not move them (value, the user's words, when)
PINNED = {
    "forum_minutes": (5, "사용자 11-25: 포럼은 허용되는 만큼 최대로 올림 (시장 제한 5분)"),
    "stale.h24": (-0.3, "사용자 11-26 재고 털기: 24시간 넘은 재고 −30% (21:00의 −35%는 22:20 되돌림: C는 값을 내려도 안 팔림)"),
    "stale.h48": (-0.45, "사용자 11-26 재고 털기: 48시간 넘은 재고 −45%"),
    # 12-02: this pin was 8 (owner 11-27) and on 11-29 16:32 it reverted the owner's NEWER order of 16:24 (commit 589d775,
    # "at most 2 units a lot, like SUNGJINHO") eight minutes after it was applied; nobody saw it for 2.7 days. With A/B-only
    # buying (owner 12-01) a lot passes only if every unit is A/B and fresh: 6 units 10%, 5 units 14%, 2 units 46%, 1 unit
    # 68%. 24 h to 12-02 11:00: 새청무 quotes 112, bought 16 (72 of 96 refusals were multi-unit lots with a C in them); the
    # 11:02 window bought 1 unit with 9 quotes. lee-sungsoo: 360 lots a day, median 1 unit, 495 units.
    "plan.qty_max": (2, "사용자 11-29 16:35: SUNGJINHO처럼 한 번에 2개 이하로 작게, 판 만큼 자주 (11-27의 8은 이 지시로 바뀜; A·B만 사는 규칙에서는 큰 묶음이 거의 통과하지 못함)"),
    "stock.fast_cover_hours": (2, "사용자 11-26 19:00: 잘 팔리는 품목은 2시간 판매분만"),
    "clear.hours": (36, "사용자 11-26 재고 털기: 36시간 안에 상할 재고는 원가 75%까지 정리 (21:00의 48시간·60%는 22:20 되돌림: 신선한 시금치까지 원가 아래로 팔림)"),
    "clear.cost_ratio": (0.40, "사용자 11-27 C등급 정리: 팔리기 전에 상할 단위는 원가 40%까지 (C 202개 원가 72만, 그대로면 0원)"),
    # 12-06: was 80 (owner 12-01 16:20 "재고 원가보다 회전율 — 진열은 팔리는 만큼만"). The owner's newer order of 12-06 ~02:20
    # "진열 수도 상위 가게처럼 줄여줘": the board's top food shops hold 16-116 units (middle 25), we held 218. Under
    # min_units x 0.85 ops/watch.py tells the agent to fill the shelf, which would undo the cut.
    "shelf.min_units": (25, "사용자 12-06: 진열 수도 상위 가게처럼 줄여줘 (상위 식품 가게 진열 16~116개, 중간 25개; 그 전 값 80은 12-01 지시)"),
}
# goal -> (settings that move it, True if raising the setting makes the goal worse)
HARMS = {
    "cash_trend": (("stock.window_budget", "stock.fast_budget", "stock.ceiling", "stock.fast_share", "stock.fast_cover_hours", "stock.multiplier",
                    "stock.floor", "plan.qty_max", "plan.market_depth"), True),
    "stock_cost": (("stock.fast_budget", "stock.ceiling", "stock.fast_share", "stock.fast_cover_hours", "stock.multiplier",
                    "stock.floor", "plan.qty_max", "plan.market_depth"), True),
    "share_lead": (("price.fresh", "price.long_life", "price.goods", "price.match_gap", "forum_minutes"), True),
    "shelf": (("stock.ceiling", "shelf.min_units", "shelf.max_units", "shelf.rival_ratio"), False),
    "spoil": (("stock.fast_cover_hours", "stock.fast_share", "plan.qty_max"), True),
}
PRICE_LEVELS = ("price.fresh.A", "price.fresh.B", "price.fresh.C", "price.long_life.d14", "price.long_life.d5",
                "price.long_life.short", "price.goods.A", "price.goods.B", "price.goods.C")
LOOPS = {  # key in watch_state / state file -> most seconds between runs
    "findings": 1800, "tasks": 1800, "pricer": 1800, "card": 3600,
}
ROLE_FILES = {"auditor": ("audit.json", "at", 3 * 3600), "strategist": ("strategy.json", "at", 9 * 3600),
              "reviewer": ("review.json", "at", 6 * 3600)}


# owner 12-01 19:32 "그럼 A와 B만 사도록 해줘봐. C는 손해만 나잖아": the shop buys grade A and B only. A food unit is C when
# under 45% of its shelf life is left (market/server.py FOOD_GRADES); the restock tool reads these settings before it pays
# for a drawn lot. 7 days of our own buys: units bought as C lost 2,259 each (31-77% never sold), A earned 1,973, B 454-1,114.
# The one C unit of 12-01 came in through an exception the operator opened for rice (plan.buy_c_ok_sku, 15:45-16:35).
C_LINE = 0.45
NO_C_WHY = "사용자 12-01 19:32: A와 B만 매입 (C는 손해만 남)"


def no_c_fixes(params):
    """Settings that would let a grade C unit be bought, as [{path, old, new}] (new None = delete the key)."""
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    out = []
    plan, quote, rl = params.get("plan") or {}, params.get("quote") or {}, params.get("restock_lots") or {}
    bg = plan.get("buy_grades_food")
    if not (isinstance(bg, list) and bg and set(bg) <= {"A", "B"}):      # ["A", "B"], or ["A"] should the owner ever want A only
        out.append({"path": "plan.buy_grades_food", "old": plan.get("buy_grades_food"), "new": ["A", "B"]})
    if plan.get("buy_c_ok_sku") not in (None, []):
        out.append({"path": "plan.buy_c_ok_sku", "old": plan.get("buy_c_ok_sku"), "new": []})
    skip = quote.get("skip_goods_grade")
    if skip is not None and not (isinstance(skip, list) and "C" in skip):
        out.append({"path": "quote.skip_goods_grade", "old": skip, "new": sorted(set((skip if isinstance(skip, list) else []) + ["C"]))})
    d = rl.get("fresh_min_default")
    if not num(d) or d < C_LINE:
        out.append({"path": "restock_lots.fresh_min_default", "old": d, "new": 0.5})
    for name in ("fresh_min", "fresh_min_by_shelf"):
        for k, v in (rl.get(name) or {}).items() if isinstance(rl.get(name), dict) else []:
            if num(v) and v < C_LINE:            # a per-SKU or per-shelf bar under the C line would let C through
                out.append({"path": f"restock_lots.{name}.{k}", "old": v, "new": None if name == "fresh_min" else 0.5})
    return out


def apply_direct(cfg, fixes, role="selfcheck"):
    """Write the no-C settings back (lists and deletions, which brain.apply_params does not do) and log each change."""
    if not fixes:
        return []
    cur = json.loads(PARAMS.read_text(encoding="utf-8"))
    done = []
    for f in no_c_fixes(cur):                       # recomputed on the file as it is now
        node, keys = cur, f["path"].split(".")
        for k in keys[:-1]:
            node = node.setdefault(k, {})
        if f["new"] is None:
            node.pop(keys[-1], None)
        else:
            node[keys[-1]] = f["new"]
        done.append(dict(f, why=NO_C_WHY))
    if done:
        cur["version"] = int(cur.get("version") or 0) + 1
        cur["updated"] = S.now_kst().isoformat(timespec="seconds")
        cur["updated_by"] = role
        tmp = PARAMS.with_name(".params.json.tmp")
        tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(PARAMS)
        with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as fh:
            for d in done:
                fh.write(json.dumps(dict(d, role=role, ts=int(time.time())), ensure_ascii=False) + "\n")
    return done


def F(id_, severity, title, evidence, cause="", action=None):
    return {"id": "system:" + id_, "severity": severity, "title": title, "evidence": evidence, "cause": cause,
            "action": action or {"kind": "none"}}


def _get(d, path):
    for k in path.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def param_log(cfg, hours=6):
    now = time.time()
    try:
        rows = [json.loads(x) for x in (cfg["dir"] / "logs" / "params.jsonl").read_text(encoding="utf-8").splitlines()[-600:] if x.strip()]
    except (OSError, ValueError):
        return []
    return [r for r in rows if (r.get("ts") or 0) >= now - hours * 3600]


def share_now(cfg):
    m = (S.read_json(cfg["state_dir"] / "watch_state.json", {}) or {}).get("market_position") or {}
    st = S.read_json(cfg["state_dir"] / "status.json", None) or S.read_json(cfg["dir"] / "app" / "status.json", {}) or {}
    mt = st.get("metrics") or {}
    return mt.get("share_1h"), mt.get("share_3h")


def run(cfg, ws=None, now=None):
    now = now or time.time()
    ws = ws if ws is not None else (S.read_json(cfg["state_dir"] / "watch_state.json", {}) or {})
    params = S.read_json(PARAMS, {}) or {}
    out, fixes = [], []
    log = param_log(cfg)

    # pinned settings
    # user 11-26: the clearance markdown (stale -30%/-45%, clear 36 h) runs only while the stock's cost is over the ceiling;
    # under it the usual markdown comes back (-20%/-33%, 22 h), so the margin and the price to list can beat the #1's
    pins = dict(PINNED)
    try:
        inv_ = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
        if sum(int(u.get("cost") or 0) for u in inv_) <= int((params.get("stock") or {}).get("ceiling") or 0):
            pins.update({"stale.h24": (-0.2, "재고가 상한 아래: 털기 끝, 평소 할인"), "stale.h48": (-0.33, "재고가 상한 아래: 털기 끝, 평소 할인"),
                         "clear.hours": (22, "재고가 상한 아래: 털기 끝, 평소 정리")})
    except Exception:  # noqa: BLE001
        pass
    for path, (value, why) in pins.items():
        cur = _get(params, path)
        if cur is not None and cur != value:
            who = next((r for r in reversed(log) if r.get("path") == path), {})
            fixes.append({"path": path, "value": value, "why": f"selfcheck: 사용자가 정한 값으로 되돌림 ({why}); {who.get('role')}의 이유: {str(who.get('why'))[:120]}"})
            out.append(F(f"pinned:{path}", "warn", f"{who.get('role') or '누군가'}가 사용자 고정값 {path}를 {cur}로 바꿈 → {value}로 되돌림",
                         {"path": path, "now": cur, "pinned": value, "by": who.get("role"), "why_given": str(who.get("why"))[:200]}, why))

    # the shop buys A and B only (owner 12-01): a setting that would let C in is put back by watch (apply_direct)
    direct = no_c_fixes(params)
    for f in direct:
        out.append(F(f"no_c:{f['path']}", "warn", f"C 매입을 허용하는 설정 {f['path']} = {f['old']} → {f['new']}로 되돌림",
                     {"path": f["path"], "now": f["old"], "wanted": f["new"]}, NO_C_WHY))

    # a role moving a number in the direction that worsens a goal that is missed now (11-25 18:06: the auditor raised
    # stock.fast_budget while cash fell and stock was over the ceiling): put it back
    sc = S.read_json(cfg["state_dir"] / "scorecard.json", {}) or {}
    missed = {i["key"] for i in sc.get("items", []) if not i.get("ok")}
    for r in log:
        p, role = str(r.get("path") or ""), r.get("role")
        if role not in ("auditor", "strategist", "analyst", "reviewer", "investigator") or now - (r.get("ts") or 0) > 1800:
            continue
        if not isinstance(r.get("new"), (int, float)) or not isinstance(r.get("old"), (int, float)) or _get(params, p) != r["new"]:
            continue
        up = r["new"] > r["old"]
        hurts = [g for g, (paths, bad_up) in HARMS.items() if g in missed and any(p == x or p.startswith(x + ".") for x in paths) and bad_up == up]
        if hurts:
            fixes.append({"path": p, "value": r["old"], "why": f"selfcheck: 미달 목표 {', '.join(hurts)}를 더 나쁘게 하는 방향의 변경({role} {r['old']}→{r['new']})이라 되돌림"})
            out.append(F(f"harm:{p}", "warn", f"{role}가 미달 목표({', '.join(hurts)})를 악화시키는 {p} {r['old']}→{r['new']} → 되돌림",
                         {"why_given": str(r.get("why"))[:200]}, "목표 방향 규칙"))

    # heavy model held
    esc = S.read_json(cfg["state_dir"] / "escalation.json", {}) or {}
    if esc.get("level") == "heavy" and esc.get("since") and now - float(esc["since"]) > 2 * 3600:
        reasons = [str(x.get("why"))[:60] for x in (esc.get("reasons") or [])[:5]]
        out.append(F("heavy_stuck", "warn", f"에이전트가 {(now - float(esc['since'])) / 3600:.1f}시간째 무거운 모델", {"reasons": reasons},
                     "계속 켜진 경보나 반복 사건이 무거운 모델을 붙잡음"))

    # spend pace
    try:
        rows = [json.loads(x) for x in (cfg["dir"] / "logs" / "llm_usage.jsonl").read_text(encoding="utf-8").splitlines()[-3000:] if x.strip()]
        spent = sum(float(r.get("cost_usd") or 0) for r in rows)
        last3 = sum(float(r.get("cost_usd") or 0) for r in rows if (r.get("ts") or 0) >= now - 3 * 3600) / 3
        try:                                                 # the investigator runs on the Claude Code account: count it too
            inv = [json.loads(x) for x in (cfg["dir"] / "logs" / "investigations.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
            spent += sum(float(r.get("cost_usd") or 0) for r in inv)
            last3 += sum(float(r.get("cost_usd") or 0) for r in inv if (r.get("at") or 0) >= now - 3 * 3600) / 3
        except (OSError, ValueError):
            pass
        llm = json.loads((OPS / "llm.json").read_text(encoding="utf-8")).get("budget") or {}
        total = float(llm.get("total_usd") or 500)
        import brain
        close = datetime.fromisoformat(brain.EXPECTED_CLOSE).timestamp()
        hours_left = max(1.0, (close - now) / 3600)
        allowed = (total - spent) / hours_left
        ev = {"spent_usd": round(spent, 2), "last_3h_per_hour": round(last3, 2), "allowed_per_hour": round(allowed, 2),
              "hours_to_expected_close": round(hours_left)}
        if last3 > 1.5 * allowed:
            out.append(F("spend_pace", "warn", f"LLM 시간당 ${last3:.2f} > 예산이 허용하는 ${allowed:.2f}", ev,
                         "이 속도면 마감 전에 예산이 바닥남 (무거운 모델 사용 시간 확인)"))
    except Exception:
        pass

    # loops that stopped
    for k, most in LOOPS.items():
        at = (ws.get(k) or {}).get("at")
        if k == "pricer":
            at = (S.read_json(cfg["state_dir"] / "pricer.json", {}) or {}).get("at")
        if at and now - float(at) > most:
            out.append(F(f"stale:{k}", "warn", f"{k} 점검이 {(now - float(at)) / 60:.0f}분째 안 돎", {"last": at}, "watch.py 오류나 멈춤"))
    for role, (fname, key, most) in ROLE_FILES.items():
        at = (S.read_json(cfg["state_dir"] / fname, {}) or {}).get(key)
        if at and now - float(at) > most:
            out.append(F(f"stale:{role}", "warn", f"{role}가 {(now - float(at)) / 3600:.1f}시간째 안 돎", {"last": at}, "brain.py 오류나 멈춤"))

    # stock flat while over the ceiling: the fast-line budget per window follows the cost we sold (11-25 16:30: net worth
    # +82k/h but cash -96k/h, because fast lines at 350k a window bought more than we sold; the grade is cash)
    try:
        import market_db
        stock = params.get("stock") or {}
        series = (market_db.metrics(cfg).get("networth") or {}).get("series") or []
        scost = series[-1][2] if series else None
        ceil = float(stock.get("ceiling") or 0)
        offers = {o.get("unit"): int(o.get("cost") or 0) for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")
                  if o.get("t", 0) >= now - 6 * 3600}
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        db = market_db.connect(cfg)
        try:
            # 11-25: the base is the 3-hour average per 20 minutes (the 1-hour base let one slow stretch cut the budget, the
            # shelf emptied, sales fell further); share_lead is the scorecard's test (our 1-hour deals vs the top rival's)
            sold_cost = sold_rev = 0
            n1 = {}
            for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (now - 3 * 3600,)):
                d = json.loads(r["data"] or "null") or {}
                shop = S.norm_url(d.get("shop"))
                if shop in mine:
                    sold_cost += offers.get(d.get("unit"), 0)
                    amt = int(d.get("amount") or 0)
                    sold_rev += amt - amt // 100 - 210          # what the wallet took in
                if r["ts"] >= now - 3600:
                    n1[shop] = n1.get(shop, 0) + 1
            n_me = sum(v for k, v in n1.items() if k in mine)
            n_rival = max([v for k, v in n1.items() if k not in mine] or [0])
        finally:
            db.close()
        # the agent may call restock twice in one window and the budget is per call (11-25 18:44/18:45, 19:03/19:05):
        # count the calls per window in the last 2 hours and split the budget
        calls = []
        for line in (cfg["dir"] / "logs" / "react.jsonl").read_text(encoding="utf-8").splitlines()[-1500:]:
            try:
                rr = json.loads(line)
            except ValueError:
                continue
            if rr.get("action") == "restock" and (rr.get("ts") or 0) >= now - 7200 and '"bought": [[' in str(rr.get("observation")):
                calls.append(int(rr["ts"]) // 1200)
        from collections import Counter as _C
        per = _C(calls)
        calls_per_window = max(1.0, sum(per.values()) / max(len(per), 1))
        cur = int(stock.get("fast_budget") or 0)
        if (params.get("endgame") or {}).get("no_buy"):      # the endgame stopped buying: never hand out a budget again
            scost = None
        if scost is not None:
            # USER GOAL 11-25 21:05: credits AND net worth must both rise. A window may spend at most what we sold at cost
            # in the last 20 minutes (the hour's sold cost / 3), whatever the ceiling: the stock's cost stays flat and the
            # whole gain (sale - fee - cost) lands in the wallet. Best sellers get deeper only by not buying slow SKUs
            # (ops/depth.py targets come first inside this budget), never by a bigger budget. Below the shelf target the
            # window may spend 20% more so the shelf can recover.
            units = sum(1 for _ in ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or [])
            shelf_low = units and units < 0.9 * float((params.get("shelf") or {}).get("min_units") or 0)
            per_window = sold_cost / 9 * (1.2 if shelf_low else 1.0)
            # 11-27 12:05 (user, "판 만큼만 사기"): in 24 h we bought 328k more than we sold at cost and spoiled 403k, while
            # SUNGJINHO bought what it sold (+7k) and gained cash faster. stock.budget: a window spends sold cost x `x` (0.9);
            # the depth-gap and cash-lead extras and the flow floors are off, EXCEPT while the share guard is on (our 1 h deals
            # under the top rival's in the last 2 full hours) or around payday (needs.json, 3 h before to the day after).
            bmode = stock.get("budget") or {}
            lean = bmode.get("mode") == "sold_x"
            extras_ok = True
            if lean:
                per_window = sold_cost / 9 * float(bmode.get("x", 0.9))
                # 11-27 20:50 (owner): the share-guard extras are off (budget.share_extras false); payday prep stays
                extras_ok = (bmode.get("share_extras", True) and share_guard(cfg)) or payday_window(cfg)
            # 11-26 00:30 (user: secure the share): the best sellers' gap to depth.targets is bought too, as long as a
            # window spends under 90% of what the wallet took in (3 h average per 20 min): cash still rises every window
            inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
            tg = (params.get("depth") or {}).get("targets") or {}
            have, ucost = {}, {}
            for u in inv:
                have[u.get("sku")] = have.get(u.get("sku"), 0) + 1
                ucost[u.get("sku")] = int(u.get("cost") or 0)
            gap = sum(max(0, t - have.get(k, 0)) * ucost.get(k, 6000) for k, t in tg.items())
            if sold_rev and extras_ok:
                per_window = min(max(per_window, sold_cost / 9 + gap), sold_rev / 9 * 0.9)
            # 11-26 06:00 (user: share 1st lost again): the cap refused 20-28 fresh lots an hour (state/buys.jsonl why=fbud:
            # eggs, kimchi, rice, tofu, ssam) while 61% of the shelf was grade C, so customers took fresh goods at
            # SUNGJINHO (36 of its 42 sales in 90 min were our customers). While we lead in cash, the lead above a 60k
            # buffer may pay for the best sellers' gap, a third per window: cash stays 1st, the shelf gets fresh stock.
            cash_ev = next((x.get("evidence") or {} for x in (S.read_json(cfg["state_dir"] / "findings.json", {}) or {}).get("findings", [])
                            if x.get("id") == "cash_rank"), {})
            lead = -(cash_ev.get("gap") or 0) if cash_ev.get("rank") == 1 else 0
            if gap and lead > 60000 and extras_ok:
                per_window += min(gap, (lead - 60000) / 3)
            # 11-26 KST evening (user: "70%로 낮춰줘", stock plan): while params.stock_plan runs and the stock's cost is over
            # the ceiling, a window spends at most 70% of the cost sold (no depth-gap or cash-lead extras); depth targets
            # still come first inside it, so the best sellers keep their depth while slow lines run down
            sp = params.get("stock_plan") or {}
            scost_now = sum(int(u.get("cost") or 0) for u in inv)
            if sp.get("start") and not sp.get("ended") and time.time() >= float(sp.get("paused_until") or 0) \
                    and scost_now > int(stock.get("ceiling") or 0):
                per_window = min(per_window, 0.7 * sold_cost / 9)
            # one step may cut the budget by 20% at most, always (11-26: the cut applied only while we trailed, so the moment
            # we led for a while it fell 43%, the shelf shrank and the share was lost again); cuts at least 30 min apart
            old_wb = int(stock.get("window_budget") or 0)
            wb_recent = any(r.get("path") == "stock.window_budget" and r.get("ts", 0) >= now - 1800
                            for r in market_db.jsonl(cfg["dir"] / "logs" / "params.jsonl")[-200:])
            if old_wb:
                per_window = max(per_window, 0.8 * old_wb)
            # 11-26 23:10 (user approved: fresh flow inside a cash guard): the budget fell with sales (70k -> 20k by 23:00)
            # and the 23:04 window could not buy eggs, 취나물 or tea (fbud). stock.flow: at least min_window per window while
            # our cash is at or above cash_ok; under cash_floor at once low_window (no 20%/30-min smoothing); in between as
            # computed. Depth flow targets (ops/depth.py) keep each purchase to the fresh shortfall, so stock still falls.
            flow = stock.get("flow") or {}
            force_low = False
            if flow:
                try:
                    last = json.loads((cfg["dir"] / "logs" / "board.jsonl").read_text(encoding="utf-8").splitlines()[-1])
                    cash = next((x.get("cash") for x in last.get("shops") or [] if x.get("name") == cfg["name"]), None)
                except (OSError, ValueError, IndexError):
                    cash = None
                if cash is not None and cash < float(flow.get("cash_floor") or 0):
                    per_window, force_low = float(flow.get("low_window") or 20000), True
                elif cash is not None and cash >= float(flow.get("cash_ok") or 0):
                    per_window = max(per_window, float(flow.get("min_window") or 0) if extras_ok else float(bmode.get("floor", 30000)))
                # 11-26: at 20-40k a window the big egg lot (~60k) was refused by fbud, so the shelf could not go fresh and the
                # share fell. Outside the cash floor the limit never drops under one lot; units stay bounded by depth's fresh
                # shortfall (flow_targets) and the sell-through of each SKU, so the higher limit does not add stock by itself.
                if not force_low:
                    per_window = max(per_window, float(flow.get("lot_floor") or 60000) if extras_ok else float(bmode.get("floor", 30000)))
            want = int(max(20000, min(250000, per_window / max(1, calls_per_window))) // 10000 * 10000)
            wb = int(max(20000, min(250000, per_window)) // 10000 * 10000)
            if force_low:
                want = wb
            if wb_recent and old_wb and wb < old_wb and not force_low:
                want, wb = cur or want, old_wb
            # 11-28 14:00 owner ("식품 매입 예산 바닥 15만 … 돈을 마구마구 써도 되니까 잘 돌아가게"): the cash brake set 20k a
            # window at 12:49-13:44 while appliances had taken the cash; food lots were refused (fbud 2-5 a window), our food
            # sales halved (30 -> 14 in 2 h) and the shelf went 60% grade C. Food never gets less than stock.food_floor a
            # window, cash brake or not; depth.targets (fresh shortfall) still bound what is bought, so this is a ceiling.
            ff_ = float(stock.get("food_floor") or 0)
            if ff_:
                want, wb = max(want, int(ff_)), max(wb, int(ff_))
            # 11-28 04:00 owner (냉장고 시험): a big-ticket line in depth.flow.big {sku: max unit cost} needs one unit's cost
            # on top of the usual budget while we hold fewer than its core count; otherwise restock refuses it ('fbud')
            try:
                big_ = {k: v for k, v in ((((params.get("depth") or {}).get("flow") or {}).get("big") or {}).items()) if not str(k).startswith("_")}
                if big_:
                    inv_ = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
                    core_ = (((params.get("depth") or {}).get("flow") or {}).get("core") or {})
                    # 11-28 10:40 owner "매입한도 풀어줘": a fridge sold 2 min after it came in, one a window (600k cap); room for
                    # every short big-ticket line up to its lot_max this window, no fixed cap (owner 10:50), 1M cash kept
                    lm_ = (((params.get("depth") or {}).get("flow") or {}).get("lot_max") or {})
                    need_ = sum(float(c_) * min(int(lm_.get(k, 1)), int(core_.get(k, 0)) - sum(1 for u in inv_ if u.get("sku") == k))
                                for k, c_ in big_.items() if sum(1 for u in inv_ if u.get("sku") == k) < int(core_.get(k, 0)))
                    if need_:
                        # 11-28 10:50 owner "110만 이런거를 그냥 없애": no fixed cap; only keep 1M cash after the window
                        # (bankruptcy line is far below; a fridge sells in minutes and the money comes back)
                        cash_ = float(((S.read_json(cfg.get("out") or (cfg["dir"] / "app" / "status.json"), {}) or {}).get("agent") or {}).get("credits") or 0)
                        room_ = max(0.0, cash_ - 1000000) if cash_ else want + need_
                        want = int(min(room_, want + need_) // 10000 * 10000)
                        wb = max(wb, want)
            except Exception as e:  # noqa: BLE001
                print("selfcheck big", e, flush=True)
            if cur != want and (not cur or abs(want - cur) >= 0.15 * cur):
                fixes.append({"path": "stock.fast_budget", "value": want,
                              "why": f"selfcheck 현금·순자산·점유율: 3시간 판 원가 {sold_cost:,}, 들어온 돈 {sold_rev:,}, 주력 부족분 {gap:,} → 창당 {wb:,} (호출당 {want:,})"})
            if int(stock.get("window_budget") or 0) != wb:
                fixes.append({"path": "stock.window_budget", "value": wb, "why": f"selfcheck 창당 전체 매입 한도 = 3시간 평균 20분 판 원가 ({sold_cost:,}/9)"})
    except Exception as e:  # noqa: BLE001
        print("selfcheck budget", type(e).__name__, e, flush=True)

    # 11-26 10:10 (user: net worth flat, stock expiring): restock's fast list wants market sales x fast_share x cover
    # hours; at 1.0 it bought the whole market's demand while we sell a third of it (flounder 58 bought, 17 sold, 13
    # expired). fast_share follows our 6-hour share of deals x 1.3, between 0.3 and 0.8.
    try:
        import market_db
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        db = market_db.connect(cfg)
        try:
            tot = ours = 0
            for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=?", (now - 6 * 3600,)):
                d = json.loads(r["data"] or "null") or {}
                tot += 1
                ours += S.norm_url(d.get("shop")) in mine
        finally:
            db.close()
        if tot >= 60:
            fs = round(min(0.8, max(0.3, ours / tot * 1.3)), 2)
            curfs = float((params.get("stock") or {}).get("fast_share") or 0)
            if abs(fs - curfs) >= 0.08:
                fixes.append({"path": "stock.fast_share", "value": fs,
                              "why": f"selfcheck 폐기 방지: fast 줄 목표 = 시장 판매 x 우리 6시간 점유율 {ours}/{tot} x 1.3 = {fs}"})
    except Exception:
        pass

    # 11-26: the director's playbook rides on every agent call as the proxy's system_suffix (brain.write_playbook). A
    # suffix once made Sonnet refuse every step: if 3+ agent calls (and 20%+) were refused since it last changed, remove it.
    try:
        llm_p = Path(__file__).resolve().parent / "llm.json"
        lj = json.loads(llm_p.read_text(encoding="utf-8"))
        pb_at = (S.read_json(cfg["state_dir"] / "brain_state.json", {}) or {}).get("playbook_at") or 0
        if lj["clients"]["agent"].get("system_suffix") and pb_at:
            n = bad = 0
            for line in (cfg["dir"] / "logs" / "llm_usage.jsonl").read_text(encoding="utf-8").splitlines()[-600:]:
                u = json.loads(line)
                if u.get("client") == "agent" and (u.get("ts") or 0) >= max(pb_at, now - 1800):
                    n += 1
                    bad += u.get("status") == "refusal" or u.get("stop_reason") == "refusal"
            if bad >= 3 and bad >= 0.2 * n:
                (cfg["dir"] / "state" / "playbook.off").write_text(str(int(now)), encoding="utf-8")
                lj["clients"]["agent"]["system_suffix"] = None
                tmp = llm_p.with_name(".llm.json.tmp")
                tmp.write_text(json.dumps(lj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                tmp.replace(llm_p)
                out.append(F("playbook_refused", "warn", f"지침서를 붙인 뒤 에이전트 호출 {n}건 중 {bad}건 거절 → 지침서 뗌",
                             {"calls": n, "refusals": bad}, "system_suffix가 모델 거절을 부름", {"kind": "removed"}))
    except Exception:
        pass

    # our record against the market's
    fl = S.read_json(cfg["dir"] / "state" / "forum_last.json", {}) or {}
    _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=80", timeout=15)
    if isinstance(posts, list) and fl.get("t"):
        ours = [x for x in posts if x.get("author") == cfg["name"]]
        last_market = max([x.get("ts") or 0 for x in ours] or [0])
        if float(fl["t"]) - last_market > 900:
            out.append(F("own_records:forum", "warn", "에이전트 기록엔 포럼 글이 있는데 시장 포럼엔 없음",
                         {"agent_record": fl.get("t"), "market_last": last_market}, "글이 거절되거나 다른 이름으로 올라감"))
    return {"at": int(now), "findings": out, "fixes": fixes, "direct": direct}


if __name__ == "__main__":
    r = run(S.config())
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))


def share_guard(cfg, now=None):
    """True when our deals were under the top rival's in each of the last 2 full hours (ledger)."""
    import sqlite3 as _sq
    now = now or time.time()
    try:
        db = _sq.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
        url2 = {u.rstrip("/"): n for n, u in db.execute("select distinct name, url from shops") if u}
        behind = []
        top = int(now // 3600) * 3600                   # the last two full clock hours
        for a in (top - 3600, top - 7200):
            c = {}
            for (d,) in db.execute("select data from ledger where kind='settle' and ts>=? and ts<?", (a, a + 3600)):
                d = json.loads(d)
                if d.get("buyer"):
                    n_ = url2.get((d.get("shop") or "").rstrip("/"), "?")
                    c[n_] = c.get(n_, 0) + 1
            ours = c.pop(cfg["name"], 0)
            behind.append(ours < max(c.values() or [0]))
        db.close()
        return all(behind)
    except Exception:  # noqa: BLE001
        return True                                    # unsure: keep the extras (the old behaviour)


def payday_window(cfg, now=None):
    nd = S.read_json(cfg["dir"] / "state" / "needs.json", {}) or {}
    pts = float(nd.get("next_payday_ts") or 0)
    now = now or time.time()
    return bool(pts) and pts - 3 * 3600 <= now <= pts + 2 * float(nd.get("day_len_s") or 3600)
