#!/usr/bin/env python3
"""HQ: the shop's numbers for the mini app's top bar (app/status.json), every 2 minutes. No model, no secrets:
the public ledger and shop list, and the shop's own visit log."""
import argparse, json, time, urllib.request
from pathlib import Path


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-status"}), timeout=30) as r:
        return json.load(r)


def alarms(now, last_sale_ts, hold):
    """12-03 (owner, diagnosis 5): the top bar says when the shop has stopped: no sale for 30 minutes, or buying held for 15.
    Alarm only; nothing is released or bought from here."""
    out = []
    if last_sale_ts and now - last_sale_ts >= 1800: out.append(f"판매 0 · {int((now - last_sale_ts) // 60)}분째")
    if hold and now - float(hold.get("ts") or now) >= 900: out.append(f"매입 멈춤 {int((now - float(hold['ts'])) // 60)}분째: {str(hold.get('why'))[:40]}")
    return out


assert alarms(10000, 10000 - 1800, None) == ["판매 0 · 30분째"] and alarms(10000, 10000 - 60, None) == []
assert alarms(10000, 9990, {"ts": 10000 - 900, "why": "대사"}) == ["매입 멈춤 15분째: 대사"] and alarms(10000, 9990, {"ts": 9500}) == []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--name", default="아마-ZONE")
    a = ap.parse_args()
    root = Path(a.dir)
    st = {}
    try: st = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): pass
    urls = set(st.get("urls") or [])
    sales, revenue, last, last_ts = 0, 0, None, None
    after, pages = 3500, 40                               # 12-05 20:3x (diagnosis): from seq 3500 every time was 170+ pages (240 s timeout from 19:24)
    if st.get("after") and st.get("count") is not None:  # settle_state.json already counts our settles; only what came after it is read
        sales, revenue, after, pages = int(st["count"]), int(st.get("revenue") or 0), int(st["after"]), 400
        if st.get("sales"):
            z = st["sales"][-1]; last_ts = float(z.get("ts") or 0)
            last = time.strftime("%H:%M ", time.gmtime(last_ts + 9 * 3600)) + str(z.get("name") or "")[:14]
    while pages > 0:
        pages -= 1
        rows = get(f"{a.market}/api/ledger?after={after}")
        rows = rows if isinstance(rows, list) else rows.get("entries", [])
        if not rows: break
        for x in rows:
            d = x.get("data") or {}
            if x.get("kind") == "join" and d.get("name") == a.name and d.get("url"): urls.add(d["url"].rstrip("/"))
            if x.get("kind") == "settle" and str(d.get("shop", "")).rstrip("/") in urls | {a.name}:
                sales += 1; revenue += int(d.get("amount") or 0)
                last = time.strftime("%H:%M ", time.gmtime(x["ts"] + 9 * 3600)) + str(d.get("name") or "")[:14]; last_ts = float(x["ts"])
        after = rows[-1]["seq"]
        if len(rows) < 500: break
    me = next((s for s in get(f"{a.market}/api/shops")["shops"] if s["name"] == a.name), {})
    board = get(f"{a.market}/api/board"); board = board if isinstance(board, list) else board.get("shops") or []
    rank = next((s.get("rank") for s in board if s.get("name") == a.name), None)
    visits = []
    try:
        for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines():
            v = json.loads(l)
            if v.get("from") not in ("test", "운영자-점검", "서명-점검") and not str(v.get("from")).startswith("guest-"): visits.append(v)
    except (OSError, ValueError): pass
    now = time.time()
    out = {"sales": sales, "revenue": revenue, "last_sale": last, "skus": len(me.get("stock") or {}),
           "units": sum((me.get("stock") or {}).values()), "reviews": len(me.get("reviews") or []), "rank": rank,
           "visits": len(visits), "visits_1h": sum(1 for v in visits if v["ts"] > now - 3600),
           "updated": time.strftime("%H:%M 기준", time.gmtime(now + 9 * 3600))}
    try: hold = json.loads((root / "hq" / "buy_hold.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): hold = None
    out["alarms"] = alarms(now, last_ts, hold)
    (root / "app" / "status.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("[status]", out)


if __name__ == "__main__":
    main()
