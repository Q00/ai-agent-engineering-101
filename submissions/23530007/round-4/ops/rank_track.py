#!/usr/bin/env python3
"""Board rank experiment: does a better customer experience move the market board's rank? (user 11-26 06:40)

    .venv/bin/python ops/rank_track.py            print the timeline since the experiment started
    .venv/bin/python ops/rank_track.py --mark     append a row now to logs/rank_track.jsonl (watch does this every 30 min)

The board order comes from the operator's private scorer (MARKET_SCORER, Q00/agent-market server.py ranked_view). Cash
fits it only loosely (Spearman .79) and olstjr has been 1st since 11-25 16:23 with 300k+ less cash than us; ratings do
not exist in Round 4 and forum reputation does not fit. The experiment changes what customers live through (fresher
food, fewer short-dated first offers, a new checkout after a failed payment) and records, per board snapshot: our
rank, the shop ranked 1st, the cash gap to it, and our customer-experience numbers over the last 3 hours (share of
C-grade sales, expired cost, payment-failure complaints). The start and the changes are in params.json "rank_exp".
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

PAYFAIL = re.compile(r"결제.{0,12}(거절|실패|안 ?됐|안 ?돼|오류)|서명.{0,10}(맞지|확인되지)|tx not found|unit_in_stock|못 ?받")


def snapshot(cfg, now=None):
    now = now or time.time()
    board = [json.loads(x) for x in (cfg["dir"] / "logs" / "board.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    last = board[-1] if board else {"ts": 0, "shops": []}
    rows = [x for x in last["shops"] if x.get("rank")]
    me = next((x for x in rows if x["name"] == cfg["name"]), {})
    top = next((x for x in rows if x["rank"] == 1), {})
    mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
    db = market_db.connect(cfg)
    try:
        n = c = 0
        for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=?", (now - 3 * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            if S.norm_url(d.get("shop")) in mine:
                n += 1
                c += d.get("grade") == "C"
        exp = sum((json.loads(r["data"] or "null") or {}).get("cost") or 0 for r in db.execute(
            "select data from ledger where kind='expire' and round>=4 and ts>=?", (now - 3 * 3600,))
            if (json.loads(r["data"] or "null") or {}).get("shop") == cfg["name"])
    finally:
        db.close()
    _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=100", timeout=20)
    payfail = 0
    if isinstance(posts, list):
        payfail = sum(1 for p in posts if p.get("role") == "buyer" and p.get("ts", 0) >= now - 3 * 3600
                      and cfg["name"] in (p.get("text") or "") and PAYFAIL.search(p.get("text") or ""))
    return {"ts": int(now), "board_ts": last["ts"], "rank": me.get("rank"), "first": top.get("name"),
            "cash": me.get("cash"), "gap_to_first_cash": (me.get("cash") or 0) - (top.get("cash") or 0) if top else None,
            "deals_3h": n, "c_share_3h": round(c / n, 3) if n else None, "expired_3h": exp, "payfail_posts_100": payfail}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mark", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    if a.mark:
        row = snapshot(cfg)
        with open(cfg["dir"] / "logs" / "rank_track.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps(row, ensure_ascii=False))
        return
    p = cfg["dir"] / "logs" / "rank_track.jsonl"
    exp = json.loads((OPS / "params.json").read_text(encoding="utf-8")).get("rank_exp") or {}
    print("experiment:", json.dumps(exp, ensure_ascii=False))
    for x in (json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()) if p.exists() else []:
        t = time.strftime("%m-%d %H:%M", time.localtime(x["ts"]))
        tag = "기준" if exp.get("start") and x["ts"] < exp["start"] else "실험"
        print(f"{t} [{tag}] 순위 {x['rank']} (1위 {x['first']}, 현금 차 {x['gap_to_first_cash']:+,}) · 3h 거래 {x['deals_3h']} · "
              f"C등급 {x['c_share_3h']} · 폐기 {x['expired_3h']:,} · 결제불만 {x['payfail_posts_100']}")


if __name__ == "__main__":
    main()
