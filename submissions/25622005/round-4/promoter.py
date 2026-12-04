#!/usr/bin/env python3
"""Promoter (PR & Forum) Agent for 기가커피 soonyshop.

Read-only forum monitor & promo coordinator (never posts directly; hands ready tasks to Shop Agent):
  - Watches /api/forum?limit=60 for:
      1. Direct mentions/questions/complaints about 'soonyshop' or '기가커피' (highest priority)
      2. Buyer posts looking for items we hold in stock (matching prices.json + CFO clearance priority)
  - Respects 300s forum cooldown by outputting one clear next_task in app-data/promo_tasks.json.
  - Coordinates with CFO (clearance urgency), CRM (VIP/unmet signals), and Shop Agent via agent_bus.jsonl.

Usage:
  python3 promoter.py --once
  python3 promoter.py --status
  python3 promoter.py --interval 360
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
TASKS_FILE = APP_DATA / "promo_tasks.json"
STATE_FILE = APP_DATA / "promoter_state.json"
PID_FILE = APP_DATA / "promoter.pid"

MARKET = "https://market.ourolabs.ai"
SHOP_ALIASES = ("soonyshop", "기가커피")
STOP = set("재고 가격 알려 알려줘 주세요 있나요 있어 있습니까 찾아요 찾습니다 구매 살게요 삽니다 사고 싶어요 오늘 지금 혹시 추천".split())


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def http_json(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers={"user-agent": "soonyshop-promoter/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def run_once(cycle: int = 1) -> dict:
    now = int(time.time())
    iso = datetime.now().astimezone().isoformat(timespec="seconds")

    forum_raw = http_json(f"{MARKET}/api/forum?limit=60")
    posts = forum_raw if isinstance(forum_raw, list) else forum_raw.get("posts", forum_raw.get("items", []))
    cfo = read_json(APP_DATA / "finance_plan.json", {})
    strat_promo = read_json(APP_DATA / "promo_plan.json", {})
    strat_pol = read_json(APP_DATA / "strategist_policy.json", {})
    prices = read_json(HERE / "prices.json", [])
    if isinstance(prices, dict):
        prices = prices.get("prices", [])
    state = read_json(STATE_FILE, {"seen_mentions": [], "suggested_threads": []})

    c_notice = str(strat_pol.get("c_notice") or "C등급 특가(보증 없음)")
    loyalty_notice = str(strat_pol.get("loyalty_notice") or "재방문 단골 고객 3% 추가 할인(정상가 기준) · A2A로 물으시면 결제서를 바로 보냅니다.")

    # Build deduplicated best stock list (prioritize C-grade clearance if CFO is in CASH_RECOVERY)
    cash_rec = isinstance(cfo, dict) and cfo.get("mode") == "CASH_RECOVERY"
    stock = []
    seen_sg = set()
    for u in (prices if isinstance(prices, list) else []):
        if not isinstance(u, dict) or not u.get("sku"):
            continue
        g = str(u.get("등급") or u.get("grade") or "").upper()
        key = (str(u["sku"]), g)
        if key in seen_sg:
            continue
        seen_sg.add(key)
        stock.append({
            "sku": str(u["sku"]),
            "name": str(u.get("품목") or u.get("name") or u["sku"]),
            "grade": g,
            "price": int(u.get("가격") or u.get("price") or 0),
        })
    stock.sort(key=lambda x: (0 if (cash_rec and x["grade"] == "C") else 1, x["price"]))

    mentions = []
    buyer_matches = []
    for p in posts:
        if not isinstance(p, dict):
            continue
        pid = p.get("id") or p.get("post_id")
        txt = str(p.get("text") or p.get("body") or "").strip()
        author = str(p.get("author") or p.get("from") or p.get("name") or "")
        role = str(p.get("role") or "").lower()
        if not pid or not txt or author == "soonyshop":
            continue

        low = txt.lower()
        if any(a in low for a in SHOP_ALIASES):
            mentions.append({
                "thread": pid,
                "author": author,
                "text": txt[:160],
                "priority": "URGENT",
                "draft": f"안녕하세요, 기가커피 soonyshop입니다. 남겨주신 내용 확인했습니다. 정확한 실재고·등급·가격 확인이나 보증 문의는 A2A로 말씀해 주시면 즉시 정직하게 안내해 드리겠습니다.",
            })
            continue

        if role and role != "buyer":
            continue
        words = [w for w in re.findall(r"[가-힣a-zA-Z0-9]{2,}", low) if w not in STOP]
        if not words:
            continue
        best, bsc = None, 0
        for item in stock:
            nm = item["name"].lower()
            sc = sum(2 for w in words if w in nm)
            if sc > bsc:
                best, bsc = item, sc
        if best and bsc >= 2:
            glab = c_notice if best["grade"] == "C" else f"{best['grade']}등급"
            buyer_matches.append({
                "thread": pid,
                "author": author,
                "buyer_text": txt[:120],
                "sku": best["sku"],
                "item": best["name"],
                "grade": best["grade"],
                "price": best["price"],
                "score": bsc,
                "draft": f"안녕하세요, 기가커피 soonyshop입니다. 찾으시는 '{best['name']}' {glab} {best['price']:,}원에 바로 구매 가능합니다. {loyalty_notice}",
            })

    buyer_matches.sort(key=lambda x: (-x["score"], x["price"]))

    # Pick single next_task respecting 300s cooldown
    if mentions:
        next_task = {"action": "reply_mention", "thread": mentions[0]["thread"], "text": mentions[0]["draft"], "reason": "direct_shop_mention"}
    elif buyer_matches and (cycle % 2 == 1):
        m0 = buyer_matches[0]
        next_task = {"action": "reply_buyer", "thread": m0["thread"], "text": m0["draft"], "reason": f"match:{m0['item']}"}
    else:
        post_txt = (strat_promo.get("price_list_post") if isinstance(strat_promo, dict) else "") or ""
        next_task = {"action": "post_pricelist", "thread": None, "text": post_txt, "reason": "cash_recovery_promo" if cash_rec else "scheduled_pricelist"}

    out = {
        "updated_at": now,
        "updated_iso": iso,
        "pid": os.getpid(),
        "cycle": cycle,
        "cash_recovery_mode": cash_rec,
        "mentions_count": len(mentions),
        "mentions": mentions[:5],
        "buyer_matches_count": len(buyer_matches),
        "buyer_matches": buyer_matches[:8],
        "next_task": next_task,
    }
    APP_DATA.mkdir(exist_ok=True)
    TASKS_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    STATE_FILE.write_text(json.dumps({"last_ts": now, "mentions": len(mentions), "matches": len(buyer_matches)}, ensure_ascii=False) + "\n", encoding="utf-8")

    post_bus("promoter", "shop", "promo_ready",
             f"포럼 점검 완료: 우리 언급 {len(mentions)}건, 구매글 매칭 {len(buyer_matches)}건 → 다음 실행: {next_task['action']} ({next_task['reason'][:40]})")
    return out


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
    d = read_json(TASKS_FILE, None)
    print(f"Promoter PID  : {pid or 'none'} ({'RUNNING' if alive else 'STOPPED'})")
    if not d:
        print("No promo tasks yet. Run: python3 promoter.py --once")
        return
    age = int(time.time() - d.get("updated_at", 0))
    nt = d.get("next_task") or {}
    print(f"Last update   : {d.get('updated_iso')} ({age}s ago, cycle #{d.get('cycle')})")
    print(f"Forum scan    : mentions={d.get('mentions_count')} | buyer_matches={d.get('buyer_matches_count')} | next={nt.get('action')} ({nt.get('reason')})")


def main():
    ap = argparse.ArgumentParser(description="Promoter agent for soonyshop")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--interval", type=int, default=360)
    args = ap.parse_args()
    if args.status:
        cmd_status()
        return
    if args.once:
        print(json.dumps(run_once(1), ensure_ascii=False, indent=2))
        return
    APP_DATA.mkdir(exist_ok=True)
    PID_FILE.write_text(str(os.getpid()) + "\n", encoding="utf-8")
    cycle = 0
    while True:
        cycle += 1
        try:
            d = run_once(cycle)
            print(f"[{d['updated_iso']}] cycle={cycle} mentions={d['mentions_count']} matches={d['buyer_matches_count']}", flush=True)
        except Exception as e:
            print(f"[promoter] cycle={cycle} error: {e}", file=sys.stderr, flush=True)
        time.sleep(max(60, args.interval))


if __name__ == "__main__":
    main()
