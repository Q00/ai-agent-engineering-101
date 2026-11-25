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
}
# goal -> (settings that move it, True if raising the setting makes the goal worse)
HARMS = {
    "cash_trend": (("stock.fast_budget", "stock.ceiling", "stock.fast_share", "stock.fast_cover_hours", "stock.multiplier",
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
    "findings": 1800, "tasks": 1800, "pricer": 1800, "card": 3600, "multi": 3600,
}
ROLE_FILES = {"auditor": ("audit.json", "at", 3 * 3600), "strategist": ("strategy.json", "at", 9 * 3600),
              "reviewer": ("review.json", "at", 6 * 3600)}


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
    for path, (value, why) in PINNED.items():
        cur = _get(params, path)
        if cur is not None and cur != value:
            who = next((r for r in reversed(log) if r.get("path") == path), {})
            fixes.append({"path": path, "value": value, "why": f"selfcheck: 사용자가 정한 값으로 되돌림 ({why}); {who.get('role')}의 이유: {str(who.get('why'))[:120]}"})
            out.append(F(f"pinned:{path}", "warn", f"{who.get('role') or '누군가'}가 사용자 고정값 {path}를 {cur}로 바꿈 → {value}로 되돌림",
                         {"path": path, "now": cur, "pinned": value, "by": who.get("role"), "why_given": str(who.get("why"))[:200]}, why))

    # price levels raised while share falls
    s1, s3 = share_now(cfg)
    for r in log:
        p = str(r.get("path") or "")
        if p in PRICE_LEVELS and r.get("role") in ("strategist", "analyst", "auditor") and isinstance(r.get("new"), (int, float)) \
                and isinstance(r.get("old"), (int, float)) and r["new"] > r["old"] and now - (r.get("ts") or 0) < 3600:
            if s1 is not None and s3 is not None and s1 < s3 and _get(params, p) == r["new"]:
                fixes.append({"path": p, "value": r["old"], "why": f"selfcheck: 1시간 점유율 {s1:.0%} < 3시간 {s3:.0%}인데 {r.get('role')}가 가격을 올림"})
                out.append(F(f"price_raise:{p}", "warn", f"{r.get('role')}가 점유율 하락 중에 {p} {r['old']}→{r['new']} → 되돌림",
                             {"share_1h": s1, "share_3h": s3, "why_given": str(r.get("why"))[:200]}, "11-25 13:18 가격 인상으로 1위를 잃은 규칙"))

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

    # tug of war: a path moved by two roles in opposite directions within 6 h
    by = defaultdict(list)
    for r in log:
        if isinstance(r.get("new"), (int, float)) and isinstance(r.get("old"), (int, float)) and r.get("role") not in ("pricer",):
            by[r["path"]].append(r)
    for p, rs in by.items():
        roles = {r.get("role") for r in rs}
        dirs = {(r["new"] > r["old"]) for r in rs}
        if len(rs) >= 3 and len(roles) >= 2 and len(dirs) == 2:
            out.append(F(f"tug:{p}", "info", f"{p}를 {', '.join(sorted(roles))}가 6시간 안에 {len(rs)}번 오르내림",
                         {"changes": [(r.get("role"), r["old"], r["new"]) for r in rs][-5:]}, "역할끼리 줄다리기: 전략가가 방향을 정해야 함"))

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
            sold_cost = 0
            for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=?", (now - 3600,)):
                d = json.loads(r["data"] or "null") or {}
                if S.norm_url(d.get("shop")) in mine:
                    sold_cost += offers.get(d.get("unit"), 0)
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
        if scost and ceil:
            want = 350000 if scost < ceil else int(max(30000, min(350000, sold_cost / 3 * 1.0 / max(1, calls_per_window))) // 10000 * 10000)
            if cur and abs(want - cur) >= 0.2 * cur:
                fixes.append({"path": "stock.fast_budget", "value": want,
                              "why": f"selfcheck 재고 유지: 재고 원가 {scost:,} {'>' if scost >= ceil else '<'} 상한 {ceil:,.0f}, 지난 1시간 판 원가 {sold_cost:,} → 창당 빠른 줄 예산 {want:,}"})
    except Exception:
        pass

    # an assumption far from the data
    fs = _get(params, "stock.fast_share")
    if s3 is not None and fs and s3 > 0 and fs > 2.5 * s3:
        out.append(F("assumption:fast_share", "info", f"빠른 줄 필요량은 시장의 {fs:.0%} 기준인데 실제 3시간 점유율 {s3:.0%}",
                     {"fast_share": fs, "share_3h": s3}, "점유율 회복을 노린 의도적 값이면 그대로; 폐기가 늘면 낮춤"))

    # our record against the market's
    fl = S.read_json(cfg["dir"] / "state" / "forum_last.json", {}) or {}
    _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=80", timeout=15)
    if isinstance(posts, list) and fl.get("t"):
        ours = [x for x in posts if x.get("author") == cfg["name"]]
        last_market = max([x.get("ts") or 0 for x in ours] or [0])
        if float(fl["t"]) - last_market > 900:
            out.append(F("own_records:forum", "warn", "에이전트 기록엔 포럼 글이 있는데 시장 포럼엔 없음",
                         {"agent_record": fl.get("t"), "market_last": last_market}, "글이 거절되거나 다른 이름으로 올라감"))
    return {"at": int(now), "findings": out, "fixes": fixes}


if __name__ == "__main__":
    r = run(S.config())
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
