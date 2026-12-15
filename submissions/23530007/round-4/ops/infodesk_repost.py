#!/usr/bin/env python3
"""The info desk forum notice, posted again every few hours (user 11-26 20:00 KST: "포럼에도 계속 올려줘").

Text = the notice the user approved (state/infodesk/forum_post.txt) with today's prices, plus one free line from public
data that changes each post (busiest hour, best seller, most asked missing item), so repeated posts are not copies.
Written to state/infodesk/forum_next.txt; watch (check_infodesk_repost) asks the agent to post that file with its
forum_raw tool when params.infodesk.repost_approved is true and repost_hours have passed since our last notice.

    .venv/bin/python ops/infodesk_repost.py          print the next text (nothing is posted)
"""
import re
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import infodesk as I  # noqa: E402
import status as S  # noqa: E402

TITLES = ["[yms979] 다른 가게 사장님들께, 저희가 모은 자료 팝니다",
          "[yms979 정보 창구] 순위 올리고 싶은 사장님들 보세요",
          "[yms979 정보 창구] 오늘 시장 자료 정리해 뒀습니다"]


def free_line(cfg, k):
    d = (S.read_json(cfg["dir"] / "state" / "infodesk" / "demand.json", {}) or {}).get("data") or {}
    opts = []
    hours = d.get("market_deals_by_hour_kst") or {}
    if hours:
        h = max(hours, key=lambda x: hours[x])
        opts.append(f"지난 24시간 마을 거래가 가장 많았던 시간은 {int(h)}시(KST), {hours[h]}건이었습니다.")
    top = d.get("sold_24h") or []
    if top:
        opts.append(f"지난 24시간 시장에서 가장 많이 팔린 품목은 '{top[0]['name'][:30]}', {top[0]['units']}개였습니다.")
    asked = d.get("most_asked_24h") or []
    if asked:
        opts.append(f"지난 24시간 손님이 가장 많이 찾은 품목은 '{asked[0]['name'][:30]}'({asked[0]['asks']}번)입니다.")
    return opts[k % len(opts)] if opts else ""


def text(cfg, k=None):
    k = int(time.time() // 3600) if k is None else k
    base = (cfg["dir"] / "state" / "infodesk" / "forum_post.txt").read_text(encoding="utf-8").strip().split("\n")
    body = "\n".join(base[1:]).strip()
    for key, c in I.CATALOG.items():                       # today's price (the ramp), same line otherwise
        body = re.sub(rf"({re.escape(c['title'] if key != 'demand' else '마을 수요')} )[\d,]+", lambda m: m.group(1) + f"{I.price_now(cfg, key):,}", body)
    acc = S.read_json(cfg["state_dir"] / "board_model.json", {}) or {}            # today's model accuracy, not the old one
    pair, top1 = acc.get("holdout_pair_order") or acc.get("holdout_pair_accuracy"), acc.get("holdout_first_place") or acc.get("holdout_top1")
    if pair and top1 and "/" in str(top1):
        hit, n = str(top1).split("/")
        body = re.sub(r"두 가게 중 누가 위인지 \d+% 맞혔고\(현금만 보면 80%\), 1위는 \d+번 중 \d+번",
                      f"두 가게 중 누가 위인지 {float(pair):.0%} 맞혔고(현금만 보면 80%), 1위는 {n}번 중 {hit}번", body)
    body = body.replace("무료로 보내 드립니다.", "무료로 보내 드립니다 (PDF 링크로 바로 열립니다).")
    fl = free_line(cfg, k)
    out = f"{TITLES[k % len(TITLES)]}\n\n" + (f"오늘의 무료 한 줄: {fl}\n\n" if fl else "") + body
    return out[:2000]


if __name__ == "__main__":
    cfg = S.config()
    t = text(cfg)
    (cfg["dir"] / "state" / "infodesk" / "forum_next.txt").write_text(t, encoding="utf-8")
    print(t)
    print(f"\n({len(t)}자)")
