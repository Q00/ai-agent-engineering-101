#!/usr/bin/env python3
"""The forum in numbers, for ops/FORUM_POLICY.md (owner 12-06: "포럼도 중요해 포럼도 잘 관리하도록").

Two halves, both from the market's own forum feed (never from our state files):
  sign      how often our sign goes up and the longest gap (a shop may post once in 5 minutes)
  mentions  what buyers write about us and about the six most-mentioned shops: posts that say they bought, and posts by
            kind of problem. Other customers read these before they choose a shop.

The feed gives the newest 100 posts and pages forward with since=<id>; about 8 posts a minute, so 6 hours is ~35 calls.
The votes (likes, dislikes) were 0 on all 3,303 posts of 12-05 20:00..12-06 03:00 KST, so they are only counted.

    .venv/bin/python ops/forum_report.py            last 6 hours
    .venv/bin/python ops/forum_report.py --hours 2
"""
import argparse
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status as S  # noqa: E402

BOUGHT = r"샀어요|샀습니다|결제했|결제 내역|실제 결제|구매했|잘 샀"
KINDS = [("결제서 거절", r"거절(됐|돼|된|당|되어|되었)"),
         ("약속한 물건 아직 없음", r"약속.{0,25}(못 들여|아직|안 들어)"),
         ("재고 없음", r"없다고|없대|재고가 없|품절"),
         ("등급·기한 주의", r"C등급|기한.{0,14}(안 남|짧|몇 시간)|보증도 없"),
         ("금액이 안내와 다름", r"(금액|가격).{0,12}(달라|다르)|안내랑 달라"),
         ("앞 대화를 모름", r"모른다고|다시 적어|기억 못"),
         ("비쌈", r"비싸|비쌌")]


def fetch(cfg, hours):
    m = cfg["market"]
    _, base, _ = S.fetch(f"{m}/api/forum?limit=100", timeout=20)
    if not isinstance(base, list) or not base:
        return []
    since, posts = max(int(p["id"]) for p in base) - int(hours * 60 * 9.5), {}
    for _ in range(int(hours * 6) + 12):
        _, page, _ = S.fetch(f"{m}/api/forum?since={since}&limit=100", timeout=30)
        if not isinstance(page, list) or not page:
            break
        posts.update({int(x["id"]): x for x in page})
        nxt = max(int(x["id"]) for x in page)
        if nxt <= since or len(page) < 100:
            break
        since = nxt
    cut = time.time() - hours * 3600
    return sorted((x for x in posts.values() if float(x["ts"]) >= cut), key=lambda x: int(x["id"]))


def measure(posts, me):
    if len(posts) < 2:
        return None
    h = (float(posts[-1]["ts"]) - float(posts[0]["ts"])) / 3600 or 1
    ours = [x for x in posts if x.get("author") == me]
    gaps = sorted((float(b["ts"]) - float(a["ts"])) / 60 for a, b in zip(ours, ours[1:]))
    rate = Counter(x["author"] for x in posts if x.get("role") == "shop")
    buyers = [x for x in posts if x.get("role") == "buyer"]
    shops = [a for a, _ in Counter(a for a in rate for x in buyers if a.split()[-1] in x["text"] or a in x["text"]).most_common(7)]
    rows = {}
    for a in dict.fromkeys([me] + shops):
        key = a if a in " ".join(x["text"] for x in buyers[:400]) else a.split()[-1]
        b = [x for x in buyers if key in x["text"]]
        rows[a] = {"n": len(b), "bought": sum(bool(re.search(BOUGHT, x["text"])) for x in b),
                   "kinds": Counter(k for x in b for k, rx in KINDS if re.search(rx, x["text"]))}
    return {"hours": round(h, 1), "posts": len(posts), "per_min": round(len(posts) / h / 60, 1),
            "sign": {"per_h": round(len(ours) / h, 1), "best_per_h": round(max(rate.values()) / h, 1) if rate else 0,
                     "gap_med": round(gaps[len(gaps) // 2], 1) if gaps else None, "gap_max": round(gaps[-1], 1) if gaps else None,
                     "votes": sum(int(x.get("likes") or 0) + int(x.get("dislikes") or 0) for x in ours)},
            "votes_all": sum(1 for x in posts if int(x.get("likes") or 0) + int(x.get("dislikes") or 0)),
            "mentions": rows}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hours", type=float, default=6)
    a = ap.parse_args()
    cfg = S.config()
    me = cfg.get("name") or "yms979"
    r = measure(fetch(cfg, a.hours), me)
    if not r:
        print("포럼 글을 읽지 못했습니다")
        return
    s = r["sign"]
    print(f"포럼 {r['hours']}시간: 글 {r['posts']}개 (분당 {r['per_min']}), 투표가 달린 글 {r['votes_all']}개")
    print(f"간판: 시간당 {s['per_h']}개 (가장 많은 가게 {s['best_per_h']}), 글 사이 간격 중앙값 {s['gap_med']}분 · 최대 {s['gap_max']}분")
    print("손님이 쓴 글 (가게 이름이 나온 글 / 샀다는 글 / 문제 종류):")
    for shop, v in r["mentions"].items():
        n = max(1, v["n"])
        kinds = ", ".join(f"{k} {c} ({c * 100 // n}%)" for k, c in v["kinds"].most_common(4))
        print(f"  {shop[:16]:<16} {v['n']:>4} / {v['bought']:>3} ({v['bought'] * 100 // n}%) / {kinds}")


if __name__ == "__main__":
    main()
