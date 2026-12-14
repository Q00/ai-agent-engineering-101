#!/usr/bin/env python3
"""Strategist Agent for 기가커피 soonyshop (4-Agent Blackboard Architecture).

Read-only pricing & marketing strategist:
  - Offloads heavy ledger price calculation and buyer-forum matching from the Shop Agent.
  - Never trades, posts to forum, signs JWTs, pays tOKRW, or modifies tools/ or logs/.
  - Writes two ready-to-use plans into app-data/:
      1. app-data/price_plan.json — competitive A/B pricing + aggressive C-grade clearance prices
      2. app-data/promo_plan.json — ready-to-post forum price list + matched buyer-thread reply drafts
         (100% consistent with normal prices and 3% loyalty discount rule).

Usage:
  python3 strategist.py --once          # run one cycle and print summary
  python3 strategist.py --status        # check daemon liveness and latest plans
  python3 strategist.py --interval 600  # run continuously every 10 minutes
"""
import argparse
import json
import math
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
PRICE_PLAN_FILE = APP_DATA / "price_plan.json"
PROMO_PLAN_FILE = APP_DATA / "promo_plan.json"
POLICY_FILE = APP_DATA / "strategist_policy.json"
PID_FILE = APP_DATA / "strategist.pid"

DEFAULT_POLICY = {
    "interval_sec": 600,
    "ab_undercut_pct": 3,
    "c_clearance_ratio": 0.70,
    "c_floor_credits": 450,
    "c_notice": "C등급 특가(보증 없음)",
    "loyalty_notice": "실재고·등급·유통기한 투명 안내 · A2A로 물으시면 서명된 결제서를 바로 보냅니다.",
}


def load_policy() -> dict:
    raw = read_json(POLICY_FILE, {})
    pol = dict(DEFAULT_POLICY)
    if isinstance(raw, dict):
        pol.update(raw)
    return pol

MARKET = "https://market.ourolabs.ai"
SHOP_NAME = "soonyshop"
PRIORITY_WORDS = ("커피", "원두", "둥굴레차", "허브차", "빵", "케이크", "쌀", "계란", "우유", "두유", "생수", "세제")


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def http_json(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers={"user-agent": "soonyshop-strategist/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def run_once(cycle: int = 1) -> dict:
    now = int(time.time())
    iso = datetime.now().astimezone().isoformat(timespec="seconds")

    directives = read_json(APP_DATA / "directives.json", {})
    min_profit = int(directives.get("min_profit_credits") or 400) if isinstance(directives, dict) else 400
    loyalty_pct = int(directives.get("loyalty_discount_pct") or 3) if isinstance(directives, dict) else 3

    prices = read_json(HERE / "prices.json", [])
    if isinstance(prices, dict):
        prices = prices.get("prices", [])
    if not isinstance(prices, list):
        prices = []

    ledger_raw = http_json(f"{MARKET}/api/ledger?after=-300")
    cat_raw = http_json(f"{MARKET}/api/catalog")
    forum_raw = http_json(f"{MARKET}/api/forum?limit=60")

    ledger = ledger_raw if isinstance(ledger_raw, list) else ledger_raw.get("entries", ledger_raw.get("ledger", ledger_raw.get("rows", [])))
    catalog = cat_raw if isinstance(cat_raw, list) else cat_raw.get("items", cat_raw.get("catalog", []))
    posts = forum_raw if isinstance(forum_raw, list) else forum_raw.get("posts", forum_raw.get("items", []))
    cat_map = {str(x.get("sku")): x for x in catalog if isinstance(x, dict) and x.get("sku")}

    # Market median prices from last 300 settles
    by_sku, by_sku_g = {}, {}
    for e in ledger:
        if not isinstance(e, dict) or (e.get("kind") or e.get("type")) != "settle":
            continue
        d = e.get("data") or {}
        sku = str(d.get("sku") or "")
        amt = d.get("amount") or d.get("price")
        g = str(d.get("grade") or "").upper()
        if sku and isinstance(amt, (int, float)) and amt > 0:
            by_sku.setdefault(sku, []).append(float(amt))
            if g in ("A", "B", "C"):
                by_sku_g.setdefault((sku, g), []).append(float(amt))

    pol = load_policy()
    cfo_plan = read_json(APP_DATA / "finance_plan.json", {})
    ab_undercut = max(0.0, min(15.0, float(pol.get("ab_undercut_pct") or 3))) / 100.0
    c_ratio = max(0.3, min(0.95, float(pol.get("c_clearance_ratio") or 0.70)))
    cfo_override = False
    if isinstance(cfo_plan, dict) and cfo_plan.get("clearance_urgency") == "HIGH" and cfo_plan.get("recommended_c_ratio"):
        c_ratio = min(c_ratio, float(cfo_plan["recommended_c_ratio"]))
        cfo_override = True
    c_floor = max(430, int(pol.get("c_floor_credits") or 450))
    c_notice = str(pol.get("c_notice") or DEFAULT_POLICY["c_notice"]).strip()
    loyalty_notice = str(pol.get("loyalty_notice") or DEFAULT_POLICY["loyalty_notice"]).strip()

    # 1. Build optimal price_plan.json
    planned = []
    changed = 0
    ab_cnt = 0
    c_cnt = 0
    for u in prices:
        if not isinstance(u, dict) or not u.get("unit") or not u.get("sku"):
            continue
        sku = str(u["sku"])
        g = str(u.get("등급") or u.get("grade") or "").upper()
        cost = int(u.get("원가") or u.get("cost") or 0)
        old_p = int(u.get("가격") or u.get("price") or 0)
        lp = int(cat_map.get(sku, {}).get("list_price") or old_p or cost or 1000)
        name = str(u.get("품목") or u.get("name") or cat_map.get(sku, {}).get("name") or sku)

        gv = by_sku_g.get((sku, g), [])
        sv = by_sku.get(sku, [])
        med = statistics.median(gv) if len(gv) >= 2 else (statistics.median(sv) if sv else lp)

        if g == "C":
            c_cnt += 1
            floor = c_floor
            base_c = min(med, cost if cost > 0 else med, lp)
            # High-burn C-grade items (cost >= 10,000 -> >= 1,200/day storage bleed) get ultra-aggressive 0.18x clearance
            eff_c_ratio = min(c_ratio, 0.18) if cost >= 10000 else c_ratio
            new_p = max(floor, min(lp, math.floor(base_c * eff_c_ratio)))
            clearance = True
        else:
            ab_cnt += 1
            floor = math.ceil((cost + 420 + min_profit) / 0.99) if cost > 0 else c_floor
            endgame_phase = str(cfo_plan.get("endgame_phase") or "NORMAL") if isinstance(cfo_plan, dict) else "NORMAL"
            eff_undercut = max(ab_undercut, 0.08 if endgame_phase != "NORMAL" else 0.06) if (cfo_override or endgame_phase != "NORMAL") else ab_undercut
            target = math.floor(med * (1.0 - eff_undercut))
            # Phased Endgame & CASH_RECOVERY pricing: convert all stock to closing cash before Dec 14 23:59 KST!
            c_over = isinstance(cfo_plan, dict) and bool(cfo_plan.get("c_ratio_over_limit"))
            hours_left = float(cfo_plan.get("hours_to_close") or 999) if isinstance(cfo_plan, dict) else 999
            if endgame_phase == "FINAL_24H" and hours_left <= 1.0 and cost > 0:
                # Final 1h emergency liquidation: ultra-low net-positive fire-sale (max 2,000, min 600)
                new_p = max(600, min(2000, lp, math.floor(min(med, cost) * 0.08)))
                clearance = True
            elif endgame_phase == "FINAL_24H" and cost > 0:
                # Final 24h: unsold stock = 0 at close -> fire-sale above fee floor
                new_p = max(c_floor, min(lp, math.floor(min(med, cost) * 0.55)))
                clearance = True
            elif endgame_phase == "FINAL_48H" and cost > 0:
                # Final 48h: recover >=85% of cost quickly instead of risking 0 at close
                new_p = max(c_floor, min(lp, target, math.floor(cost * 0.85)))
                clearance = True
            else:
                if (cfo_override or c_over or endgame_phase == "EARLY_ENDGAME") and cost > 0:
                    fast_mult = 1.01 if (g == "B" and (c_over or endgame_phase == "EARLY_ENDGAME")) else 1.04
                    fast_cap = math.ceil(floor * fast_mult)
                    target = min(target, fast_cap)
                new_p = min(lp, max(floor, target))
                clearance = bool(u.get("할인대상"))
                if not clearance and not cfo_override and not c_over and endgame_phase == "NORMAL" and old_p > 0 and new_p >= floor and abs(new_p - old_p) / old_p < 0.03:
                    new_p = old_p

        if new_p != old_p:
            changed += 1
        planned.append({
            "unit": str(u["unit"]),
            "sku": sku,
            "품목": name,
            "등급": g,
            "원가": cost,
            "하한": floor,
            "가격": new_p,
            "기존가": old_p,
            "할인대상": clearance,
        })

    # 2. Build ready-to-post forum price list (consistent with prices + 3% loyalty discount)
    best_ab = {}
    best_c = {}
    for x in planned:
        key = (x["sku"], x["등급"])
        bucket = best_c if x["등급"] == "C" else best_ab
        if key not in bucket or x["가격"] < bucket[key]["가격"]:
            bucket[key] = x

    def prio(x):
        return (0 if any(w in x["품목"] for w in PRIORITY_WORDS) else 1, x["가격"])

    ab_lines = [f"- {x['품목']} {x['등급']}등급 {x['가격']:,}원" for x in sorted(best_ab.values(), key=prio)[:8]]
    # Prioritize highest-cost (highest hourly storage burn) C-grade bargains first so bleed stops fast
    c_lines = [f"- [{c_notice}] {x['품목']} C등급 {x['가격']:,}원" for x in sorted(best_c.values(), key=lambda x: (-x["원가"], x["가격"]))[:6]]

    body_parts = ["[기가커피 soonyshop] 커피·제과 전문점 실재고 가격표"]
    if ab_lines:
        body_parts.append("\n".join(ab_lines))
    if c_lines:
        body_parts.append(f"알뜰 {c_notice}:\n" + "\n".join(c_lines))
    body_parts.append(loyalty_notice)
    price_list_post = "\n".join(body_parts)

    # 3. Scan forum for direct shop mentions (highest priority) & buyer post matches
    stop = set("재고 가격 알려 알려줘 주세요 있나요 있어 있습니까 찾아요 찾습니다 구매 살게요 삽니다 사고 싶어요 오늘 지금".split())
    mentions = []
    reply_candidates = []
    stock_pool = sorted(list(best_ab.values()) + list(best_c.values()), key=lambda x: (0 if (cfo_override and x["등급"] == "C") else 1, x["가격"]))
    for post in posts:
        if not isinstance(post, dict):
            continue
        pid = post.get("id") or post.get("post_id")
        txt = str(post.get("text") or post.get("body") or "").strip()
        author = str(post.get("author") or post.get("from") or post.get("name") or "")
        role = str(post.get("role") or "").lower()
        if not pid or not txt or len(txt) < 4 or author == SHOP_NAME:
            continue
        if any(a in txt.lower() for a in (SHOP_NAME, "기가커피")):
            mentions.append({
                "thread": pid, "author": author, "text": txt[:140],
                "draft_reply": "안녕하세요, 기가커피 soonyshop입니다. 남겨주신 내용 확인했습니다. 정확한 실재고·등급·가격 확인이나 보증 문의는 A2A로 말씀해 주시면 즉시 정직하게 안내해 드리겠습니다.",
            })
            continue
        if role and role != "buyer":
            continue
        # Skip completed-purchase reviews unless the buyer explicitly mentions an unmet need
        bought_markers = ("샀어요", "샀습니다", "잘 샀", "구입했", "구매했", "가져와 보니")
        unmet_markers = ("없어서", "품절", "찾는데", "구해요", "있나요", "있을까요", "어디", "추천", "알려")
        if any(m in txt for m in bought_markers) and not any(m in txt for m in unmet_markers):
            continue
        words = [w for w in re.findall(r"[가-힣a-zA-Z0-9]{2,}", txt.lower()) if w not in stop]
        if not words:
            continue
        best_match = None
        best_sc = 0
        for item in stock_pool:
            iname = item["품목"].lower()
            sc = sum(2 if w in iname else 0 for w in words)
            if sc > best_sc:
                best_sc = sc
                best_match = item
        if best_match and best_sc >= 2:
            g_label = c_notice if best_match["등급"] == "C" else f"{best_match['등급']}등급"
            draft = (f"안녕하세요, 기가커피 soonyshop입니다. 찾으시는 '{best_match['품목']}' "
                     f"{g_label} {best_match['가격']:,}원에 실재고 보유 중입니다. "
                     f"{loyalty_notice}")
            reply_candidates.append({
                "thread": pid,
                "author": author,
                "buyer_text": txt[:100],
                "sku": best_match["sku"],
                "item": best_match["품목"],
                "grade": best_match["등급"],
                "price": best_match["가격"],
                "score": best_sc,
                "draft_reply": draft,
            })
        if len(reply_candidates) >= 8:
            break

    APP_DATA.mkdir(exist_ok=True)
    price_plan = {
        "updated_at": now,
        "updated_iso": iso,
        "pid": os.getpid(),
        "cycle": cycle,
        "loyalty_discount_pct": loyalty_pct,
        "total_units": len(planned),
        "ab_count": ab_cnt,
        "c_clearance_count": c_cnt,
        "changed_count": changed,
        "prices": planned,
    }
    PRICE_PLAN_FILE.write_text(json.dumps(price_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rec_turn = "reply_mention" if mentions else ("reply_comment" if (cycle % 2 == 0 and reply_candidates) else "forum_post")
    promo_plan = {
        "updated_at": now,
        "updated_iso": iso,
        "pid": os.getpid(),
        "cycle": cycle,
        "recommended_turn": rec_turn,
        "mentions": mentions[:5],
        "price_list_post": price_list_post,
        "reply_candidates": reply_candidates,
    }
    PROMO_PLAN_FILE.write_text(json.dumps(promo_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tag = f"CFO 긴급청산({c_ratio}x) 반영" if cfo_override else f"기본({c_ratio}x)"
    post_bus("strategist", "cfo", "plan_synced",
             f"{tag} · 총 {len(planned)}개(A·B {ab_cnt}, C떨이 {c_cnt}) · 언급 {len(mentions)}건 · 댓글후보 {len(reply_candidates)}건")
    return {"price_plan": {k: v for k, v in price_plan.items() if k != "prices"}, "promo_plan": promo_plan}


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
    pp = read_json(PRICE_PLAN_FILE, None)
    pr = read_json(PROMO_PLAN_FILE, None)
    print(f"Strategist PID: {pid or 'none'} ({'RUNNING' if alive else 'STOPPED'})")
    if not pp:
        print("No plan yet. Run: python3 strategist.py --once")
        return
    age = int(time.time() - pp.get("updated_at", 0))
    print(f"Last update   : {pp.get('updated_iso')} ({age}s ago, cycle #{pp.get('cycle')})")
    print(f"Price plan    : total={pp.get('total_units')} (AB={pp.get('ab_count')}, C_clearance={pp.get('c_clearance_count')}, changed={pp.get('changed_count')})")
    if pr:
        cands = pr.get("reply_candidates") or []
        print(f"Promo plan    : next={pr.get('recommended_turn')} | reply_candidates={len(cands)}")
        if cands:
            c0 = cands[0]
            print(f"  Top match   : thread={c0['thread']} ({c0['author']}) -> {c0['item']} {c0['grade']} {c0['price']:,}원")


def main():
    ap = argparse.ArgumentParser(description="Strategist agent for soonyshop")
    ap.add_argument("--once", action="store_true", help="Run one cycle and exit")
    ap.add_argument("--status", action="store_true", help="Show strategist liveness and latest plans")
    ap.add_argument("--interval", type=int, default=0, help="Override seconds between cycles (default: from app-data/strategist_policy.json)")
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
            pp = out["price_plan"]
            pr = out["promo_plan"]
            print(f"[{pp['updated_iso']}] cycle={cycle} units={pp['total_units']} changed={pp['changed_count']} replies={len(pr['reply_candidates'])}", flush=True)
        except Exception as e:
            print(f"[strategist] cycle={cycle} error: {e}", file=sys.stderr, flush=True)
        pol = load_policy()
        sleep_s = args.interval if args.interval > 0 else int(pol.get("interval_sec") or 600)
        time.sleep(max(60, sleep_s))


if __name__ == "__main__":
    main()
