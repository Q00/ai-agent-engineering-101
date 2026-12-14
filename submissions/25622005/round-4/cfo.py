#!/usr/bin/env python3
"""Finance (CFO) Agent for 기가커피 soonyshop (5-Agent Blackboard Architecture).

Read-only cash-flow, ROI, and clearance controller:
  - Reads live shop wallet tOKRW balance from Maroo testnet JSON-RPC (using public address from logs, never reads .key).
  - Audits tied-up inventory capital, hourly/daily storage fee burn (0.5%/h), and market-median expected profit.
  - Outputs app-data/finance_plan.json with:
      * cash_credits, inventory_cost, hourly_storage_burn, daily_storage_burn
      * buy_allowed (False when overstock >= max_total_inventory or cash < min_cash_reserve)
      * max_spend_this_window, max_unit_cost, min_expected_profit
      * clearance_policy (dynamic C-grade discount ratio based on storage burn)
      * sku_roi (true market-median expected profit per target SKU — never uses inflated list_price!)

Usage:
  python3 cfo.py --once          # run one financial audit and print summary
  python3 cfo.py --status        # check daemon liveness and latest finance_plan
  python3 cfo.py --interval 600  # override interval (default: from app-data/cfo_policy.json)
"""
import argparse
import json
import os
import re
import statistics
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from agent_bus import post_bus

HERE = Path(__file__).resolve().parent
APP_DATA = HERE / "app-data"
PLAN_FILE = APP_DATA / "finance_plan.json"
POLICY_FILE = APP_DATA / "cfo_policy.json"
PID_FILE = APP_DATA / "cfo.pid"

MARKET = "https://market.ourolabs.ai"
MAROO_RPC = "https://rpc-testnet.maroo.io"
CREDIT_WEI = 10 ** 15  # 1,000 credits = 1 tOKRW = 10^18 wei

DEFAULT_POLICY = {
    "interval_sec": 600,
    "max_total_inventory": 60,
    "min_cash_reserve_credits": 3500000,
    "max_window_spend_credits": 80000,
    "max_unit_cost_credits": 18000,
    "min_expected_profit_credits": 500,
    "high_burn_threshold_per_hour": 3000,
}


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def load_policy() -> dict:
    raw = read_json(POLICY_FILE, {})
    pol = dict(DEFAULT_POLICY)
    if isinstance(raw, dict):
        pol.update(raw)
    return pol


def http_json(url: str, data=None, timeout: int = 15):
    headers = {"user-agent": "soonyshop-cfo/1.0"}
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["content-type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def find_shop_address() -> str:
    log_p = HERE / "logs" / "agent-kit.log"
    try:
        text = log_p.read_text(encoding="utf-8", errors="replace")
        matches = re.findall(r"shop wallet (0x[0-9a-fA-F]{40})", text)
        if matches:
            return matches[-1]
    except OSError:
        pass
    return ""


def fetch_cash_credits(addr: str) -> int | None:
    if not addr:
        return None
    try:
        res = http_json(MAROO_RPC, {"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]})
        wei = int(res.get("result", "0x0"), 16)
        return wei // CREDIT_WEI
    except Exception:
        return None


def run_once(cycle: int = 1) -> dict:
    now = int(time.time())
    iso = datetime.now().astimezone().isoformat(timespec="seconds")
    pol = load_policy()

    addr = find_shop_address()
    cash = fetch_cash_credits(addr)

    prices = read_json(HERE / "prices.json", [])
    if isinstance(prices, dict):
        prices = prices.get("prices", [])
    if not isinstance(prices, list):
        prices = []

    total_units = len(prices)
    ab_units = [u for u in prices if isinstance(u, dict) and str(u.get("등급") or u.get("grade") or "").upper() in ("A", "B")]
    c_units = [u for u in prices if isinstance(u, dict) and str(u.get("등급") or u.get("grade") or "").upper() == "C"]

    inv_cost = sum(int(u.get("원가") or u.get("cost") or 0) for u in prices if isinstance(u, dict))
    c_cost = sum(int(u.get("원가") or u.get("cost") or 0) for u in c_units)
    hourly_burn = round(inv_cost * 0.005)
    daily_burn = hourly_burn * 24

    # Market median prices from last 300 settles for true ROI evaluation
    ledger_raw = http_json(f"{MARKET}/api/ledger?after=-300")
    ledger = ledger_raw if isinstance(ledger_raw, list) else ledger_raw.get("entries", ledger_raw.get("ledger", ledger_raw.get("rows", [])))
    mkt_prices = {}
    for e in ledger:
        if not isinstance(e, dict) or (e.get("kind") or e.get("type")) != "settle":
            continue
        d = e.get("data") or {}
        sku = str(d.get("sku") or "")
        amt = d.get("amount") or d.get("price")
        if sku and isinstance(amt, (int, float)) and amt > 0:
            mkt_prices.setdefault(sku, []).append(float(amt))

    max_inv = int(pol.get("max_total_inventory") or 60)
    max_ab_inv = int(pol.get("max_ab_inventory") or 45)
    min_cash = int(pol.get("min_cash_reserve_credits") or 3500000)
    max_win = int(pol.get("max_window_spend_credits") or 80000)
    sel_win = int(pol.get("selective_window_spend_credits") or 35000)
    max_unit = int(pol.get("max_unit_cost_credits") or 9000)
    min_profit = int(pol.get("min_expected_profit_credits") or 500)
    high_burn = int(pol.get("high_burn_threshold_per_hour") or 3000)

    # Patch 4.3 Endgame countdown (storage owed at close is NOT charged unless /api/supply is called!)
    close_iso = str(pol.get("close_iso") or "2026-12-14T23:59:00+09:00")
    endgame_h = float(pol.get("endgame_no_buy_hours") or 120)
    try:
        close_ts = datetime.fromisoformat(close_iso).timestamp()
    except ValueError:
        close_ts = now + 86400 * 30
    hours_to_close = round(max(0.0, (close_ts - now) / 3600.0), 1)
    in_endgame = hours_to_close <= endgame_h
    endgame_phase = (
        "FINAL_24H" if hours_to_close <= 24 else
        "FINAL_48H" if hours_to_close <= 48 else
        "EARLY_ENDGAME" if in_endgame else "NORMAL"
    )

    # Decide cash-flow mode & window budget
    reasons = []
    if in_endgame:
        reasons.append(f"endgame_liquidation({hours_to_close:.1f}h_left_skip_supply_to_avoid_storage_charge)")
    if total_units >= max_inv:
        reasons.append(f"overstock({total_units}>={max_inv})")
    if cash is not None and cash < min_cash:
        reasons.append(f"low_cash({cash}<{min_cash})")

    cash_ok = (cash is None) or (cash >= min_cash)
    if in_endgame:
        buy_allowed = False
        mode = "ENDGAME_LIQUIDATION"
        window_budget = 0
    elif not reasons:
        buy_allowed = True
        mode = "GROWTH"
        free_cash = max(0, (cash - min_cash)) if cash is not None else max_win
        window_budget = min(max_win, int(free_cash * 0.15))
    elif cash_ok and len(ab_units) <= max_ab_inv:
        # C-grade dead stock inflates total_units, but A/B shelf is lean -> allow small selective restock of fast low-cost items
        buy_allowed = True
        mode = "SELECTIVE_RECOVERY"
        window_budget = sel_win
        reasons = []  # clear pause_reasons when buy_allowed is True so Shop Agent executes selective restock
    else:
        buy_allowed = False
        mode = "CASH_RECOVERY"
        window_budget = 0

    # Dynamic clearance aggressiveness based on Endgame phase, C-grade share (target <= 15%) & hourly storage burn
    max_c_share = float(pol.get("max_c_grade_ratio") or 0.15)
    c_share = round(len(c_units) / total_units, 3) if total_units > 0 else 0.0
    c_over_limit = c_share > max_c_share
    if endgame_phase == "FINAL_24H":
        c_ratio = 0.12
        clearance_urgency = "HIGH"
    elif endgame_phase == "FINAL_48H":
        c_ratio = 0.18
        clearance_urgency = "HIGH"
    elif in_endgame or c_share > 0.30 or len(c_units) >= 30:
        c_ratio = 0.25
        clearance_urgency = "HIGH"
    elif c_over_limit or hourly_burn >= high_burn:
        c_ratio = 0.45
        clearance_urgency = "HIGH"
    else:
        c_ratio = 0.70
        clearance_urgency = "NORMAL"

    # Evaluate true market-median ROI for analyst's top SKUs
    forecast = read_json(APP_DATA / "demand_forecast.json", {})
    targets = forecast.get("target_restock", []) if isinstance(forecast, dict) else []
    sku_roi = []
    for t in targets[:10]:
        sku = str(t.get("sku") or "")
        vals = mkt_prices.get(sku, [])
        lp = int(t.get("list_price") or 0)
        med = round(statistics.median(vals)) if vals else (round(lp * 0.85) if lp > 0 else 0)
        max_buy_cost = max(0, int(med * 0.99 - 420 - min_profit)) if med > 0 else 0
        sku_roi.append({
            "sku": sku,
            "name": t.get("name", ""),
            "bucket": t.get("bucket", "market"),
            "market_median": med,
            "max_buy_cost": min(max_unit, max_buy_cost),
            "approved": bool(buy_allowed and max_buy_cost >= 500),
        })

    plan = {
        "updated_at": now,
        "updated_iso": iso,
        "pid": os.getpid(),
        "cycle": cycle,
        "mode": mode,
        "close_iso": close_iso,
        "hours_to_close": hours_to_close,
        "endgame_phase": endgame_phase,
        "shop_wallet": addr,
        "cash_credits": cash,
        "inventory_units": total_units,
        "ab_units": len(ab_units),
        "c_units": len(c_units),
        "c_grade_ratio": c_share,
        "max_c_grade_ratio": max_c_share,
        "c_ratio_over_limit": c_over_limit,
        "inventory_cost_credits": inv_cost,
        "c_grade_cost_credits": c_cost,
        "hourly_storage_burn": hourly_burn,
        "daily_storage_burn": daily_burn,
        "buy_allowed": buy_allowed,
        "pause_reasons": reasons,
        "max_spend_this_window": window_budget,
        "max_unit_cost": max_unit,
        "min_expected_profit": min_profit,
        "clearance_urgency": clearance_urgency,
        "recommended_c_ratio": c_ratio,
        "sku_roi": sku_roi,
    }
    APP_DATA.mkdir(exist_ok=True)
    PLAN_FILE.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not buy_allowed:
        post_bus("cfo", "all", "cash_recovery",
                 f"현금 회수 모드 발동: 현금 {cash:,} / 재고 {total_units}개 / 보관료 {hourly_burn:,}/h → 매입 중단 & C등급 {c_ratio}x 떨이 요청",
                 {"mode": mode, "cash": cash, "burn": hourly_burn, "c_ratio": c_ratio})
    else:
        post_bus("cfo", "analyst", "budget_open",
                 f"매입 허용({mode}): 창당 예산 {window_budget:,} credits, 단가 상한 {max_unit:,}원, 기대순이익≥{min_profit}",
                 {"window_budget": window_budget, "max_unit_cost": max_unit})
    return plan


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
    pl = read_json(PLAN_FILE, None)
    print(f"CFO PID       : {pid or 'none'} ({'RUNNING' if alive else 'STOPPED'})")
    if not pl:
        print("No finance plan yet. Run: python3 cfo.py --once")
        return
    age = int(time.time() - pl.get("updated_at", 0))
    print(f"Last update   : {pl.get('updated_iso')} ({age}s ago, cycle #{pl.get('cycle')})")
    print(f"Mode          : {pl.get('mode')} | buy_allowed={pl.get('buy_allowed')} | window_budget={pl.get('max_spend_this_window'):,} credits")
    cash = pl.get("cash_credits")
    print(f"Cash Wallet   : {f'{cash:,} credits' if cash is not None else 'unavailable'}")
    print(f"Inventory Cap : {pl.get('inventory_units')} units (AB={pl.get('ab_units')}, C={pl.get('c_units')}) | cost={pl.get('inventory_cost_credits'):,} | burn={pl.get('hourly_storage_burn'):,}/h ({pl.get('daily_storage_burn'):,}/day)")
    if pl.get("pause_reasons"):
        print(f"Pause Reasons : {', '.join(pl['pause_reasons'])}")
    print(f"Clearance     : urgency={pl.get('clearance_urgency')} (recommended C ratio={pl.get('recommended_c_ratio')})")


def main():
    ap = argparse.ArgumentParser(description="Finance (CFO) agent for soonyshop")
    ap.add_argument("--once", action="store_true", help="Run one cycle and exit")
    ap.add_argument("--status", action="store_true", help="Show CFO liveness and latest finance plan")
    ap.add_argument("--interval", type=int, default=0, help="Override seconds between cycles (default: from app-data/cfo_policy.json)")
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
            print(f"[{out['updated_iso']}] cycle={cycle} mode={out['mode']} cash={out['cash_credits']} inv={out['inventory_units']} burn={out['hourly_storage_burn']}/h", flush=True)
        except Exception as e:
            print(f"[cfo] cycle={cycle} error: {e}", file=sys.stderr, flush=True)
        pol = load_policy()
        sleep_s = args.interval if args.interval > 0 else int(pol.get("interval_sec") or 600)
        time.sleep(max(60, sleep_s))


if __name__ == "__main__":
    main()
