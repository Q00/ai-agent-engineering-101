#!/usr/bin/env python3
"""HQ: the shop's numbers for the mini app's top bar (app/status.json), every 2 minutes. No model, no secrets:
the public ledger and shop list, and the shop's own visit log."""
import argparse, json, time, urllib.request
from pathlib import Path


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-status"}), timeout=30) as r:
        return json.load(r)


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
    sales, revenue, last = 0, 0, None
    after = 3500
    while True:
        rows = get(f"{a.market}/api/ledger?after={after}")
        rows = rows if isinstance(rows, list) else rows.get("entries", [])
        if not rows: break
        for x in rows:
            d = x.get("data") or {}
            if x.get("kind") == "join" and d.get("name") == a.name and d.get("url"): urls.add(d["url"].rstrip("/"))
            if x.get("kind") == "settle" and str(d.get("shop", "")).rstrip("/") in urls | {a.name}:
                sales += 1; revenue += int(d.get("amount") or 0)
                last = time.strftime("%H:%M ", time.gmtime(x["ts"] + 9 * 3600)) + str(d.get("name") or "")[:14]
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
    (root / "app" / "status.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("[status]", out)


if __name__ == "__main__":
    main()
