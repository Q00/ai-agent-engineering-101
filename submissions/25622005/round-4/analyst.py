#!/usr/bin/env python3
"""Analyst Agent for 기가커피 soonyshop (3-Agent Blackboard Architecture).

Read-only market & customer intelligence agent:
  - Reads public market APIs (/api/village, /api/ledger?after=-300, /api/catalog, /api/shops, /api/supply-prices)
    and local read-only files (logs/talk.jsonl, prices.json, customer_profiles.json).
  - Never trades, signs, pays, or modifies tools/ or logs/.
  - Writes shared memory files into app-data/ for the Shop Agent, Supervisor Agent, and Mini App Dashboard:
      1. app-data/customer_memory.json  — 500-household profiles (visits, regular flag, prefs, in_town thinking)
      2. app-data/demand_forecast.json  — target-customer demand forecast & target_restock list
         (applies refined C-grade penalty: halving target for active SKUs so A/B stock isn't starved,
          blocking only unsold C-grade SKUs, and avoiding surged SKUs).

Usage:
  python3 analyst.py --once          # run one analysis cycle and print summary
  python3 analyst.py --status        # check background daemon liveness & top forecast
  python3 analyst.py --interval 600  # run continuously every 10 minutes
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from agent_bus import post_bus

HERE = Path(__file__).resolve().parent
APP_DATA = HERE / "app-data"
MEMORY_FILE = APP_DATA / "customer_memory.json"
FORECAST_FILE = APP_DATA / "demand_forecast.json"
POLICY_FILE = APP_DATA / "analyst_policy.json"
PID_FILE = APP_DATA / "analyst.pid"

DEFAULT_POLICY = {
    "interval_sec": 600,
    "max_total_inventory": 60,
    "max_target_per_sku": 4,
    "core_keywords": "커피,원두,둥굴레차,허브차,빵,케이크,쌀,계란,우유,두유,생수,세제",
    "c_grade_active_mode": "halve",
}


def load_policy() -> dict:
    raw = read_json(POLICY_FILE, {})
    pol = dict(DEFAULT_POLICY)
    if isinstance(raw, dict):
        pol.update(raw)
    return pol

MARKET = "https://market.ourolabs.ai"
SHOP_NAME = "soonyshop"

KEYWORDS = [
    "커피", "원두", "아메리카노", "라떼", "둥굴레차", "허브차", "녹차", "차",
    "빵", "케이크", "과자", "샌드위치", "양갱", "쿠키",
    "쌀", "햅쌀", "현미", "계란", "달걀", "우유", "두유", "생수", "물",
    "김치", "두부", "요거트", "사과", "감귤", "과일", "세탁세제", "세제",
    "치약", "칫솔", "휴지", "화장지", "라면", "국수", "고등어", "돼지갈비",
]
CORE_KEYWORDS = ("커피", "원두", "둥굴레차", "허브차", "빵", "케이크", "쌀", "계란", "우유", "두유", "생수", "세제")


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def tail_jsonl(path: Path, limit: int = 200):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def http_json(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers={"user-agent": "soonyshop-analyst/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def run_once(cycle: int = 1) -> dict:
    now = int(time.time())
    iso = datetime.now().astimezone().isoformat(timespec="seconds")

    # 1. Fetch public market signals
    village = http_json(f"{MARKET}/api/village")
    ledger_raw = http_json(f"{MARKET}/api/ledger?after=-300")
    cat_raw = http_json(f"{MARKET}/api/catalog")
    shops_raw = http_json(f"{MARKET}/api/shops")
    try:
        surge_raw = http_json(f"{MARKET}/api/supply-prices")
    except Exception:
        surge_raw = {}

    ledger = ledger_raw if isinstance(ledger_raw, list) else ledger_raw.get("entries", ledger_raw.get("ledger", ledger_raw.get("rows", [])))
    catalog = cat_raw if isinstance(cat_raw, list) else cat_raw.get("items", cat_raw.get("catalog", []))
    shops = shops_raw.get("shops", []) if isinstance(shops_raw, dict) else (shops_raw if isinstance(shops_raw, list) else [])

    cat_map = {str(x.get("sku")): x for x in catalog if isinstance(x, dict) and x.get("sku")}

    # Surged SKUs map
    surged_skus = set()
    if isinstance(surge_raw, dict):
        for k in ("surged", "skus", "items"):
            v = surge_raw.get(k)
            if isinstance(v, dict):
                surged_skus.update(str(sk) for sk, val in v.items() if val)
            elif isinstance(v, list):
                for row in v:
                    if isinstance(row, dict) and row.get("sku"):
                        surged_skus.add(str(row["sku"]))
                    elif isinstance(row, str):
                        surged_skus.add(row)

    # Competitor stock counts per SKU
    comp_shops = {}
    for s in shops:
        if not isinstance(s, dict) or s.get("name") == SHOP_NAME:
            continue
        st = s.get("stock") or {}
        if isinstance(st, dict):
            for sku, qty in st.items():
                if int(qty or 0) > 0:
                    comp_shops[str(sku)] = comp_shops.get(str(sku), 0) + 1

    # Local inventory (prices.json) split by A/B vs C
    prices = read_json(HERE / "prices.json", [])
    if isinstance(prices, dict):
        prices = prices.get("prices", [])
    ab_stock, c_stock = {}, {}
    for p in (prices if isinstance(prices, list) else []):
        if not isinstance(p, dict) or not p.get("sku"):
            continue
        sku = str(p["sku"])
        g = str(p.get("등급") or p.get("grade") or "").upper()
        if g == "C":
            c_stock[sku] = c_stock.get(sku, 0) + 1
        elif g in ("A", "B"):
            ab_stock[sku] = ab_stock.get(sku, 0) + 1

    # 2. Build/merge shared customer memory (500 households)
    mem = read_json(MEMORY_FILE, {})
    if not isinstance(mem, dict) or "customers" not in mem:
        mem = {"customers": {}}
    customers = mem["customers"]

    # Seed from existing customer_profiles.json if present
    legacy = read_json(HERE / "customer_profiles.json", {})
    if isinstance(legacy, dict):
        for cname, info in legacy.items():
            if not isinstance(info, dict):
                continue
            c = customers.setdefault(cname, {"purchases": [], "visits": 0, "lives_in": "", "recent_thought": "", "in_town": False})
            lp = info.get("purchases")
            if isinstance(lp, list):
                for item in lp:
                    if item and item not in c["purchases"]:
                        c["purchases"].append(str(item))
                c["visits"] = max(int(c.get("visits") or 0), len(lp))
            if info.get("recent_thought") and not c.get("recent_thought"):
                c["recent_thought"] = str(info["recent_thought"])[:240]

    # Reset in_town flag, then update from /api/village
    for c in customers.values():
        c["in_town"] = False

    in_town = village.get("in_town") or []
    kw_counts = {}
    regulars_in_town = []
    for p in in_town:
        if not isinstance(p, dict):
            continue
        cname = str(p.get("name") or "").strip()
        th = str(p.get("thinking") or "").strip()
        if not cname:
            continue
        c = customers.setdefault(cname, {"purchases": [], "visits": 0, "lives_in": "", "recent_thought": "", "in_town": True})
        c["in_town"] = True
        c["lives_in"] = str(p.get("lives_in") or c.get("lives_in") or "")
        if th:
            c["recent_thought"] = th[:240]
            for kw in KEYWORDS:
                if kw in th:
                    kw_counts[kw] = kw_counts.get(kw, 0) + 1
        c["is_regular"] = int(c.get("visits") or 0) >= 1
        if c["is_regular"]:
            regulars_in_town.append({"name": cname, "visits": c["visits"], "thinking": th[:120]})

    # Market ledger recent 300 settles -> market velocity + our customer purchases
    market_sales = {}
    our_sales = {}
    for e in ledger:
        if not isinstance(e, dict) or (e.get("kind") or e.get("type")) != "settle":
            continue
        d = e.get("data") or {}
        sku = str(d.get("sku") or "")
        if not sku:
            continue
        market_sales[sku] = market_sales.get(sku, 0) + 1
        shop_str = str(d.get("shop") or "")
        buyer = str(d.get("buyer") or d.get("customer") or "").strip()
        if SHOP_NAME in shop_str or "etc-journey-holding-numeric" in shop_str:
            our_sales[sku] = our_sales.get(sku, 0) + 1
            if buyer:
                c = customers.setdefault(buyer, {"purchases": [], "visits": 0, "lives_in": "", "recent_thought": "", "in_town": False})
                c["visits"] = int(c.get("visits") or 0) + 1
                c["is_regular"] = True
                sname = cat_map.get(sku, {}).get("name") or sku
                if sname not in c["purchases"]:
                    c["purchases"].append(sname)

    # Local talk.jsonl recent inquiries + CRM unmet demand capture
    unmet_kw = {}
    for t in tail_jsonl(HERE / "logs" / "talk.jsonl", 120):
        cname = str(t.get("from") or "").strip()
        txt = str(t.get("text") or "").strip()
        rep = str(t.get("reply") or "")
        if cname and txt:
            c = customers.setdefault(cname, {"purchases": [], "visits": 0, "lives_in": "", "recent_thought": "", "in_town": False})
            c["last_inquiry"] = txt[:160]
            c["is_regular"] = int(c.get("visits") or 0) >= 1
        if any(m in rep for m in ("없습니다", "확인되지 않", "재고에 없", "품절")):
            for kw in KEYWORDS:
                if kw in txt:
                    unmet_kw[kw] = unmet_kw.get(kw, 0) + 1
                    kw_counts[kw] = kw_counts.get(kw, 0) + 2  # unmet direct inquiry boost

    # 3. Target-customer demand forecast & refined C-grade restock calculation
    pol = load_policy()
    cfo_plan = read_json(APP_DATA / "finance_plan.json", {})
    cfo_veto = isinstance(cfo_plan, dict) and cfo_plan.get("buy_allowed") is False
    max_total_inv = max(10, int(pol.get("max_total_inventory") or 60))
    total_inv_now = sum(ab_stock.values()) + sum(c_stock.values())
    max_per_sku = max(1, int(pol.get("max_target_per_sku") or 4))
    core_kws = tuple(w.strip() for w in str(pol.get("core_keywords") or "").split(",") if w.strip()) or CORE_KEYWORDS
    c_mode = str(pol.get("c_grade_active_mode") or "halve")

    target_restock = []
    restock_paused = (total_inv_now >= max_total_inv) or cfo_veto
    for sku, item in ([] if restock_paused else cat_map.items()):
        name = str(item.get("name") or "")
        cat = str(item.get("category") or "")
        text = f"{name} {cat}"
        m_sales = market_sales.get(sku, 0)
        o_sales = our_sales.get(sku, 0)

        # Match target customers' current thinking keywords
        t_hits = sum(cnt for kw, cnt in kw_counts.items() if kw in text)
        is_core = any(ck in text for ck in core_kws)
        if m_sales == 0 and t_hits == 0 and o_sales == 0:
            continue

        cur_ab = ab_stock.get(sku, 0)
        cur_c = c_stock.get(sku, 0)
        comp = comp_shops.get(sku, 0)
        surged = sku in surged_skus

        # Compute base target A/B stock from market velocity + in-town target hits
        desired_ab = min(max_per_sku, max(1, m_sales // 2 + (1 if t_hits >= 2 else 0) + (1 if is_core else 0)))

        # Refined C-grade penalty (user-approved):
        # - Unsold SKU with C stock -> block restock (0)
        # - Active/popular SKU with C stock -> halve desired_ab (or block if c_mode == 'block')
        reason = []
        if surged:
            need_qty = 0
            reason.append("surged_skip")
        elif cur_c > 0 and ((m_sales == 0 and o_sales == 0 and t_hits == 0) or c_mode == "block"):
            need_qty = 0
            reason.append("c_grade_block")
        else:
            if cur_c > 0 and c_mode == "halve":
                desired_ab = max(1, desired_ab // 2)
                reason.append("c_grade_halved")
            need_qty = max(0, desired_ab - cur_ab)
            if cur_ab == 0:
                reason.append("ab_stockout")
            if comp <= 2:
                reason.append("low_comp")
            if is_core:
                reason.append("core_brand")
            if t_hits > 0:
                reason.append(f"in_town_hits:{t_hits}")

        if need_qty > 0:
            score = m_sales * 4 + t_hits * 2 + (3 if cur_ab == 0 else 0) + (2 if comp <= 2 else 0) + (2 if is_core else 0) - cur_c
            target_restock.append({
                "sku": sku,
                "name": name,
                "ab_stock": cur_ab,
                "c_stock": cur_c,
                "need_qty": need_qty,
                "market_sales_300": m_sales,
                "target_hits": t_hits,
                "competitor_shops": comp,
                "score": score,
                "reason": ",".join(reason),
            })

    target_restock.sort(key=lambda x: (-x["score"], x["ab_stock"], x["sku"]))

    APP_DATA.mkdir(exist_ok=True)
    mem_out = {
        "updated_at": now,
        "updated_iso": iso,
        "total_profiles": len(customers),
        "in_town_count": len(in_town),
        "regulars_count": sum(1 for c in customers.values() if c.get("is_regular")),
        "customers": customers,
    }
    MEMORY_FILE.write_text(json.dumps(mem_out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    forecast_out = {
        "updated_at": now,
        "updated_iso": iso,
        "pid": os.getpid(),
        "cycle": cycle,
        "village": {
            "day": village.get("day"),
            "weekday": village.get("weekday"),
            "part": village.get("part"),
            "weather": village.get("weather"),
            "market_day": bool(village.get("market_day")),
            "payday": bool(village.get("payday")),
            "in_town_count": len(in_town),
            "wanting_to_come": int(village.get("wanting_to_come") or 0),
        },
        "total_profiles": len(customers),
        "vip_count": sum(1 for c in customers.values() if int(c.get("visits") or 0) >= 2),
        "unmet_hot_keywords": sorted(unmet_kw.items(), key=lambda x: -x[1])[:10],
        "regulars_in_town": regulars_in_town[:15],
        "in_town_keywords": sorted(kw_counts.items(), key=lambda x: -x[1])[:12],
        "surged_skus": sorted(surged_skus),
        "target_restock": target_restock[:15],
    }
    FORECAST_FILE.write_text(json.dumps(forecast_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if restock_paused:
        why = "CFO 매입 중단" if cfo_veto else f"재고 상한({total_inv_now}>={max_total_inv})"
        post_bus("analyst", "cfo", "restock_paused", f"{why} 반영 → 매입 타겟 0개 유지 (광장 {len(in_town)}명, 프로필 {len(customers)}명)")
    else:
        top3 = ", ".join(x["name"][:14] for x in target_restock[:3])
        post_bus("analyst", "shop", "forecast_ready", f"타겟 수요 {len(target_restock)}종 산출 (상위: {top3})")
    return forecast_out


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def cmd_status():
    pid = 0
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pass
    alive = pid_alive(pid)
    fc = read_json(FORECAST_FILE, None)
    print(f"Analyst PID   : {pid or 'none'} ({'RUNNING' if alive else 'STOPPED'})")
    if not fc:
        print("No forecast yet. Run: python3 analyst.py --once")
        return
    age = int(time.time() - fc.get("updated_at", 0))
    v = fc.get("village") or {}
    print(f"Last update   : {fc.get('updated_iso')} ({age}s ago, cycle #{fc.get('cycle')})")
    print(f"Village       : day {v.get('day')} {v.get('weekday')} {v.get('part')} {v.get('weather')} | in_town={v.get('in_town_count')} | profiles={fc.get('total_profiles')}")
    print(f"Top keywords  : {fc.get('in_town_keywords', [])[:6]}")
    print("Target restock (top 5):")
    for r in (fc.get("target_restock") or [])[:5]:
        print(f"  - {r['sku']} {r['name']} | need={r['need_qty']} (AB={r['ab_stock']}, C={r['c_stock']}, mkt={r['market_sales_300']}, comp={r['competitor_shops']}) [{r['reason']}]")


def main():
    ap = argparse.ArgumentParser(description="Analyst agent for soonyshop")
    ap.add_argument("--once", action="store_true", help="Run one analysis cycle and exit")
    ap.add_argument("--status", action="store_true", help="Show analyst liveness and latest forecast")
    ap.add_argument("--interval", type=int, default=0, help="Override seconds between cycles (default: from app-data/analyst_policy.json)")
    args = ap.parse_args()

    if args.status:
        cmd_status()
        return
    if args.once:
        out = run_once(cycle=1)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return

    APP_DATA.mkdir(exist_ok=True)
    PID_FILE.write_text(str(os.getpid()) + "\n", encoding="utf-8")
    cycle = 0
    while True:
        cycle += 1
        try:
            out = run_once(cycle=cycle)
            print(f"[{out['updated_iso']}] cycle={cycle} profiles={out['total_profiles']} in_town={out['village']['in_town_count']} targets={len(out['target_restock'])}", flush=True)
        except Exception as e:
            print(f"[analyst] cycle={cycle} error: {e}", file=sys.stderr, flush=True)
        pol = load_policy()
        sleep_s = args.interval if args.interval > 0 else int(pol.get("interval_sec") or 600)
        time.sleep(max(60, sleep_s))


if __name__ == "__main__":
    main()
