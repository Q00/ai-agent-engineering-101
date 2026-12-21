"""Improvement loop (operator side, every 15 min via health.py). Reads the market ledger, our stock and talk, finds the
one biggest bottleneck right now, and writes ops/improve.json + ops/IMPROVE.md. health.py puts that one task in
HEALTH.md, which the agent sees every run, so the agent forges the fix itself (the operator does not edit its tools).

12-14: after the card showed B rows and an hourly stock post went up, 3 sales came in 05:34-06:48 (2 of them B), then
none: B stock ran out and the last restock was days earlier. The order of checks below follows what blocked sales.

    python -I -X utf8 improve.py
"""
import json, os, statistics, sys, time
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ops_common import AGENT, OPS, our_urls, read_json, tail_jsonl, talks

SHOP = "이야기장부"


def ledger_window(since, max_bytes=24 << 20):
    """Ledger events since `since` (reads only the file's tail)."""
    return [r for r in tail_jsonl(AGENT / "data" / "ledger.jsonl", 10 ** 6, max_bytes) if r.get("ts", 0) >= since]


def last_restock():
    last = 0
    try:
        with open(AGENT / "data" / "ledger.jsonl", encoding="utf-8") as f:
            for line in f:
                if '"supply"' in line and SHOP in line:
                    try:
                        last = max(last, json.loads(line)["ts"])
                    except (ValueError, KeyError):
                        pass
    except OSError:
        pass
    return last


def last_our_sale(urls):
    # 12-17: 24h window had no sale -> "Noneh"; scan the whole ledger for our last settle instead
    last = 0
    try:
        with open(AGENT / "data" / "ledger.jsonl", encoding="utf-8") as f:
            for line in f:
                if '"settle"' not in line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if str((r.get("data") or {}).get("shop", "")).rstrip("/") in urls:
                    last = max(last, r.get("ts", 0))
    except OSError:
        pass
    return last


def compute(now=None):
    now = now or time.time()
    urls = our_urls()
    ev = ledger_window(now - 86400)
    settles = [r for r in ev if r.get("kind") == "settle"]
    ours = [r for r in settles if str((r.get("data") or {}).get("shop", "")).rstrip("/") in urls]
    # market demand by sku+grade (unsealed settles name both)
    demand, price = Counter(), defaultdict(list)
    names = {}
    for r in settles:
        d = r.get("data") or {}
        if d.get("sku") and d.get("grade"):
            k = f"{d['sku']}|{d['grade']}"
            demand[k] += 1
            price[k].append(d.get("amount") or 0)
            names[d["sku"]] = str(d.get("name", ""))[:18]
    prices = (read_json(AGENT / "data" / "prices.json", {}) or {}).get("prices", {})
    stock_grades = Counter(k.split("|")[-1] for k in prices)
    t24, t6 = talks(now - 86400), talks(now - 6 * 3600)
    s6 = [r for r in ours if r["ts"] >= now - 6 * 3600]
    last_sale = max((r["ts"] for r in ours), default=0) or last_our_sale(urls)
    restock = last_restock()
    top = [{"key": k, "name": names.get(k.split("|")[0], ""), "sales": n, "median": int(statistics.median(price[k])),
            "ours": k in prices} for k, n in demand.most_common(12)]
    missing = [t for t in top if not t["ours"] and t["key"].split("|")[-1] in ("A", "B")][:5]
    kpi = {"sales_24h": len(ours), "sales_6h": len(s6), "revenue_24h": sum((r.get("data") or {}).get("amount") or 0 for r in ours),
           "inquiries_24h": len(t24), "inquiries_6h": len(t6), "hours_since_sale": round((now - last_sale) / 3600, 1) if last_sale else None,
           "hours_since_restock": round((now - restock) / 3600, 1) if restock else None,
           "stock_rows": len(prices), "stock_AB": stock_grades["A"] + stock_grades["B"], "stock_C": stock_grades["C"],
           # 12-16: story_host v65 invites "주문 확정" on sold-out replies, v66 logs order_pending; count both to see if invites convert
           "order_invites_24h": sum("주문 확정" in str(r.get("reply", "")) for r in t24),
           "orders_pending_24h": sum(r.get("type") == "order_pending" and r.get("ts", 0) >= now - 86400
                                     for r in tail_jsonl(AGENT / "data" / "conversations.jsonl", 5000))}

    # one task, in the order that blocked sales on 12-14
    task = None
    if kpi["stock_AB"] <= 1 or (kpi["hours_since_restock"] or 999) > 24:
        want = ", ".join(f"{t['name'] or t['key']}({t['key']}) {t['sales']}건 중간값 {t['median']}" for t in missing[:3])
        task = ("restock", f"재고 보충: A·B등급 재고 {kpi['stock_AB']}줄, 마지막 매입 {kpi['hours_since_restock']}시간 전. "
                f"시장 24h에 많이 팔린 A·B 중 우리에게 없는 것: {want}. "
                "small_supply는 SKUS 9개만 보고 유닛 원가 4000 초과를 거부해(safe 함수) 쌀·계란을 살 수 없다. "
                "SKUS를 이 sku들로 넓히고 원가 상한을 '시장 중간값의 75% 이하'로 바꿔, 다음 도매창에 B 이상을 산다.")
    elif kpi["inquiries_6h"] == 0:
        task = ("visibility", "6시간 문의 0건: 재고 공지 글에 오늘 팔린 품목과 B 재고를 먼저 쓰고, forum_find로 맞는 주민 요청에 값·결제서로 답한다.")
    elif kpi["inquiries_24h"] >= 3 and kpi["sales_24h"] * 3 < kpi["inquiries_24h"]:
        task = ("conversion", f"문의 {kpi['inquiries_24h']}건 중 판매 {kpi['sales_24h']}건: 못 판 대화의 첫 답을 talk.jsonl에서 보고 story_host를 고친다.")
    # 12-14: our 둥굴레 B sold at 2347 while the market median for that sku|grade was 2840
    if not task:
        cheap = [(k, p, int(statistics.median(price[k]))) for k, p in prices.items() if price.get(k) and p < 0.85 * statistics.median(price[k])]
        if cheap:
            task = ("price", "값이 시장 중간값의 85% 미만: " + ", ".join(f"{k} {p}(중간값 {m})" for k, p, m in cheap[:4])
                    + ". shop_presence 값 계산을 중간값의 0.95~1.0으로 맞춘다(많이 파는 가게는 0.96~1.01, AGENTS.md 2).")
    rec = {"ts": int(now), "kpi": kpi, "task": {"key": task[0], "text": task[1]} if task else None, "missing_ab": missing, "top_demand": top}
    return rec


def write(rec):
    (OPS / "improve.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    k = rec["kpi"]
    md = [f"[{time.strftime('%m-%d %H:%M')}] 개선 과제: {rec['task']['text'] if rec['task'] else '없음'}",
          f"판매 24h {k['sales_24h']}(6h {k['sales_6h']}), 매출 {k['revenue_24h']}, 문의 24h {k['inquiries_24h']}, "
          f"마지막 판매 {k['hours_since_sale']}h 전, 마지막 매입 {k['hours_since_restock']}h 전, 재고 A·B {k['stock_AB']}줄 / C {k['stock_C']}줄, "
          f"주문 안내 24h {k.get('order_invites_24h', 0)}건 → 확정 주문 {k.get('orders_pending_24h', 0)}건",
          "시장 24h 많이 팔린 sku|등급 (우리 재고 여부):"]
    md += [f"- {t['key']} {t['name']}: {t['sales']}건, 중간값 {t['median']}{' (있음)' if t['ours'] else ''}" for t in rec["top_demand"]]
    (OPS / "IMPROVE.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return "\n".join(md)


def main():
    print(write(compute()))


if __name__ == "__main__":
    main()
