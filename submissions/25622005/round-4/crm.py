#!/usr/bin/env python3
"""CRM (Customer Relationship & Demand Signal) Agent for 기가커피 soonyshop.

Dedicated customer manager:
  - Continuously analyzes logs/talk.jsonl, unmet.json, /api/village (in_town), and app-data/customer_memory.json.
  - Captures real-time unmet customer requests (what shoppers asked our shop for that we lacked!).
  - Segments VIP/returning regulars vs at-risk customers (unmet inquiries) and identifies VIPs currently in_town.
  - Publishes app-data/crm_signals.json for Analyst (restock priority), Promoter (targeted copy), and Shop Agent.

Usage:
  python3 crm.py --once
  python3 crm.py --status
  python3 crm.py --interval 480
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

from agent_bus import post_bus

HERE = Path(__file__).resolve().parent
APP_DATA = HERE / "app-data"
SIGNALS_FILE = APP_DATA / "crm_signals.json"
PID_FILE = APP_DATA / "crm.pid"

MARKET = "https://market.ourolabs.ai"
DEMAND_KEYWORDS = [
    "커피", "원두", "라떼", "둥굴레차", "허브차", "녹차", "빵", "케이크", "과자", "강냉이",
    "쌀", "백미", "현미", "계란", "우유", "두유", "생수", "김치", "두부", "요거트",
    "사과", "감귤", "세탁세제", "세제", "청소", "치약", "칫솔", "휴지", "취나물", "나물", "생선", "고등어", "갈비",
]


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def tail_jsonl(path: Path, limit: int = 120):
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
    req = urllib.request.Request(url, headers={"user-agent": "soonyshop-crm/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def run_once(cycle: int = 1) -> dict:
    now = int(time.time())
    iso = datetime.now().astimezone().isoformat(timespec="seconds")

    talks = tail_jsonl(HERE / "logs" / "talk.jsonl", 120)
    mem = read_json(APP_DATA / "customer_memory.json", {})
    customers = mem.get("customers", {}) if isinstance(mem, dict) else {}
    try:
        village = http_json(f"{MARKET}/api/village")
    except Exception:
        village = {}

    unmet_kw = Counter()
    all_inquiry_kw = Counter()
    at_risk = []
    seen_risk = set()
    for t in talks:
        cname = str(t.get("from") or "").strip()
        q = str(t.get("text") or "")
        a = str(t.get("reply") or "")
        for kw in DEMAND_KEYWORDS:
            if kw in q:
                all_inquiry_kw[kw] += 1
        no_stock = any(m in a for m in ("없습니다", "확인되지 않", "재고에 없", "품절"))
        if no_stock:
            matched_kws = [kw for kw in DEMAND_KEYWORDS if kw in q]
            for kw in matched_kws:
                unmet_kw[kw] += 1
            if cname and cname not in seen_risk:
                seen_risk.add(cname)
                at_risk.append({"name": cname, "wanted": matched_kws[:3], "text": q[:90]})

    # VIP / returning customers & those currently in_town
    vips = []
    in_town_vips = []
    in_town_names = {str(p.get("name") or "").strip(): str(p.get("thinking") or "") for p in (village.get("in_town") or []) if isinstance(p, dict)}
    for cname, info in customers.items():
        if not isinstance(info, dict):
            continue
        visits = int(info.get("visits") or 0)
        if visits >= 2:
            vips.append({"name": cname, "visits": visits, "purchases": (info.get("purchases") or [])[:4]})
        if visits >= 1 and cname in in_town_names:
            in_town_vips.append({"name": cname, "visits": visits, "thinking": in_town_names[cname][:120]})

    vips.sort(key=lambda x: -x["visits"])
    in_town_vips.sort(key=lambda x: -x["visits"])

    out = {
        "updated_at": now,
        "updated_iso": iso,
        "pid": os.getpid(),
        "cycle": cycle,
        "talks_analyzed": len(talks),
        "total_profiles": len(customers),
        "vip_count": len(vips),
        "in_town_regulars_count": len(in_town_vips),
        "unmet_hot_keywords": unmet_kw.most_common(12),
        "top_inquiry_keywords": all_inquiry_kw.most_common(12),
        "top_vips": vips[:12],
        "in_town_vips": in_town_vips[:10],
        "at_risk_customers": at_risk[-10:],
    }
    APP_DATA.mkdir(exist_ok=True)
    SIGNALS_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    top_unmet = ", ".join(f"{k}({v})" for k, v in unmet_kw.most_common(4)) or "없음"
    post_bus("crm", "analyst", "demand_signal",
             f"최근 {len(talks)}건 응대 분석: 품절 이탈 수요 [{top_unmet}] · VIP {len(vips)}명 · 광장 단골 {len(in_town_vips)}명",
             {"unmet": unmet_kw.most_common(5), "in_town_vips": len(in_town_vips)})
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
    d = read_json(SIGNALS_FILE, None)
    print(f"CRM PID       : {pid or 'none'} ({'RUNNING' if alive else 'STOPPED'})")
    if not d:
        print("No CRM signals yet. Run: python3 crm.py --once")
        return
    age = int(time.time() - d.get("updated_at", 0))
    print(f"Last update   : {d.get('updated_iso')} ({age}s ago, cycle #{d.get('cycle')})")
    print(f"Customers     : profiles={d.get('total_profiles')} | VIP(2+)={d.get('vip_count')} | in_town_regulars={d.get('in_town_regulars_count')}")
    print(f"Unmet demand  : {d.get('unmet_hot_keywords', [])[:6]}")


def main():
    ap = argparse.ArgumentParser(description="CRM agent for soonyshop")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--interval", type=int, default=480)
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
            print(f"[{d['updated_iso']}] cycle={cycle} vips={d['vip_count']} unmet={d['unmet_hot_keywords'][:3]}", flush=True)
        except Exception as e:
            print(f"[crm] cycle={cycle} error: {e}", file=sys.stderr, flush=True)
        time.sleep(max(60, args.interval))


if __name__ == "__main__":
    main()
