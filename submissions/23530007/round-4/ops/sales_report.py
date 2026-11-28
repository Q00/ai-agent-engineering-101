#!/usr/bin/env python3
"""Food and appliance/furniture sales report for the owner's app (owner 11-28 11:10: "식품 판매 보고와 전자, 가구 판매
보고를 함께 수행해줘", next to the agent's "[조치 보고]" lines).

    .venv/bin/python ops/sales_report.py          print the report
    .venv/bin/python ops/sales_report.py --write  also write state/sales_report.txt (watch: every 10 minutes)

Only the shop agent can post in the app chat, and it must not invent numbers; so operator code writes the exact text
here and the agent posts state/sales_report.txt verbatim every 2 hours (state/playbook.md section 7).
Numbers come from market.db (our sealed rows are filled from state/sales_private.jsonl by market_db.unseal_ours).
Appliances/furniture = goods with list price >= 30,000 (Kiro Select sells only those, so its sealed deals count there).
Market food share counts sealed deals of other shops in the denominator (they hide the item; nearly all are food).
"""
import json
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

KST = 9 * 3600
WIN_H = 2


def build(cfg, now=None):
    now = now or time.time()
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    try:
        names = {}
        for _, n, u, _ in db.execute("select * from shops"):
            names[u] = n
        cat = {s: (k, lp, n) for s, k, lp, n in db.execute("select sku, kind, list_price, name from catalog")}
        P = json.loads((OPS / "params.json").read_text(encoding="utf-8"))
        labels = ((P.get("forum_appliances") or {}).get("labels") or {})

        def big(s):
            c = cat.get(s)
            return bool(c and c[0] == "goods" and (c[1] or 0) >= 30000)

        def window(t0, t1):
            w = Counter()
            items = Counter()
            for t, x in db.execute("select ts, data from ledger where kind='settle' and ts>=? and ts<?", (t0, t1)):
                d = json.loads(x)
                shop = names.get(S.norm_url(d.get("shop")), names.get(d.get("shop"), "?"))
                hidden = "sealed" in d and "amount" not in d
                if shop == "yms979":
                    if hidden:
                        w["our_hidden"] += 1
                    elif big(d.get("sku")):
                        w["our_big"] += 1
                        w["our_big_rev"] += int(d.get("amount") or 0)
                        items[labels.get(d.get("sku")) or (cat.get(d.get("sku"), ("", 0, "?"))[2] or "?")[:12]] += 1
                    else:
                        w["our_food"] += 1
                        w["our_food_rev"] += int(d.get("amount") or 0)
                    w["mkt_food"] += 0 if (not hidden and big(d.get("sku"))) else 1
                elif str(shop).startswith("Kiro"):
                    w["kiro"] += 1
                elif hidden:
                    w["mkt_food"] += 1
                elif big(d.get("sku")):
                    w["other_big"] += 1
                else:
                    w["mkt_food"] += 1
            return w, items

        cur, items = window(now - WIN_H * 3600, now)
        prev, _ = window(now - 2 * WIN_H * 3600, now - WIN_H * 3600)
        inv = json.loads((cfg["dir"] / "state" / "a2a_inv.json").read_text(encoding="utf-8")).get("inv", {}).get("units") or []
        shelf_big = Counter(labels.get(u.get("sku")) or str(u.get("name"))[:10] for u in inv if big(u.get("sku")))
        food_units = sum(1 for u in inv if not big(u.get("sku")))
        st = S.read_json(cfg.get("out") or (cfg["dir"] / "app" / "status.json"), {}) or {}
        cash = (st.get("agent") or {}).get("credits")
    finally:
        db.close()

    def share(w):
        return w["our_food"] / w["mkt_food"] if w["mkt_food"] else 0.0

    def bigshare(w):
        tot = w["our_big"] + w["kiro"] + w["other_big"]
        return w["our_big"] / tot if tot else 0.0

    # 11-28 14:30 owner: "최근 3시간 동안 우리 상점을 들른 사람의 수와 자주 들르는 사람의 수 … 다양하게 와야 가전을
    # 팔지": per 3 hours, distinct people who wrote to us, how many were new to us in 24 h, how many came once and how
    # many 3+ times (a visit = a 15-minute slot), next to the distinct customers who ordered anywhere in the market
    def visits(t0, t1):
        ses, before = {}, set()
        try:
            for line in (cfg["dir"] / "state" / "replies.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines()[-40000:]:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                w, t = r.get("who"), float(r.get("t") or 0)
                if not w or str(w).startswith(("probe", "test")):
                    continue
                if t0 - 86400 <= t < t0:
                    before.add(w)
                elif t0 <= t < t1:
                    ses.setdefault(w, set()).add(int(t // 900))
        except OSError:
            pass
        return {"people": len(ses), "new": sum(1 for w in ses if w not in before),
                "once": sum(1 for v in ses.values() if len(v) == 1), "often": sum(1 for v in ses.values() if len(v) >= 3)}

    def market_people(t0, t1):
        db2 = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
        try:
            return len({json.loads(x).get("buyer") for (x,) in db2.execute(
                "select data from ledger where kind='order' and ts>=? and ts<?", (t0, t1))} - {None})
        finally:
            db2.close()

    vc, vp = visits(now - 3 * 3600, now), visits(now - 6 * 3600, now - 3 * 3600)
    mc = market_people(now - 3 * 3600, now)
    hhmm = time.strftime("%H:%M", time.gmtime(now + KST))
    lines = [f"[판매 보고 {hhmm}, 최근 {WIN_H}시간 / 그 전 {WIN_H}시간]",
             f"최근 3시간 들른 손님: {vc['people']}명 (그 전 3시간 {vp['people']}명) · 시장에서 주문한 손님 {mc}명 · "
             f"24시간 안 처음 온 손님 {vc['new']}명 · 1번만 {vc['once']}명 · 3번 이상 {vc['often']}명",
             f"식품: {cur['our_food']}건 {cur['our_food_rev']:,}원 (전 {prev['our_food']}건) · 시장 점유 {share(cur):.0%} (전 {share(prev):.0%}) · 진열 {food_units}개",
             f"가전·가구: {cur['our_big']}대 {cur['our_big_rev']:,}원 (전 {prev['our_big']}대) · Kiro {cur['kiro']}건 · 점유 {bigshare(cur):.0%}"
             + (f" · 팔린 것 " + ", ".join(f"{k} {v}" for k, v in items.most_common(5)) if items else ""),
             "진열 가전·가구: " + (", ".join(f"{k} {v}" for k, v in sorted(shelf_big.items())) or "없음")]
    if cur["our_hidden"]:
        lines.append(f"(우리 비공개 판매 {cur['our_hidden']}건은 기록 대기 중이라 위 숫자에 아직 없음)")
    if cash:
        lines.append(f"현금 {int(cash):,}원")
    return "\n".join(lines)


def write(cfg):
    text = build(cfg)
    p = cfg["dir"] / "state" / "sales_report.txt"
    tmp = p.with_name(".sales_report.tmp")
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(p)
    return text


if __name__ == "__main__":
    cfg = S.config()
    print(write(cfg) if "--write" in sys.argv else build(cfg))
