#!/usr/bin/env python3
"""Build the owner messages for one stage of the Round 4 wind-down (12-08), from plan.json as it is now.

    python analysis/winddown.py A|B|C          -> writes ~/Desktop/han/agent-market/owner-msgs/winddown-<stage>-<n>.txt
    python analysis/winddown.py price           -> stage P: price cuts for what is left, never below cost + fee + 200

The user set the start (12-08 00:2x: "정리 일정은 오늘 낮 12시 부터 시작하자"). Round 4 closes today (week 15 demo
day); the hour is not published, so the stock should be near zero by about 19:00. Grading is not published either:
selling at or above cost helps under every measure seen (wallet, the board's Round 3 "book"), selling below cost does
not, hence the price floor.

Stages (targets only; prices, words, min_hours and buy grades are copied from plan.json unchanged), revised 12-08 01:2x:
  A 12:00  rice 8 (B only), eggs 3, every other product 1
  B 17:00  rice 6, eggs 2
  C 19:00  rice 4, eggs 1, 총각김치 / 크리넥스 / 칼국수 0
  D 21:00  everything 0 (no more buying)
  price    21:00 or later: for each product still in stock, every grade price -> max(floor, round(price * 0.9, -2)),
           floor = highest unit cost in stock for that grade + 600 rounded up to 100 (shop fee is about
           400); a price already under its floor (an aged C unit) is left as it is, never raised. Reads the last complete
           shop_ops_read in logs/react.jsonl for costs.
Each message holds at most 5 items so it stays under the kit's 1,500-character limit.
"""
import json, math, os, re, sys, time

STAGE = sys.argv[1]
OUT = os.path.expanduser("~/Desktop/han/agent-market/owner-msgs")
plan = json.load(open("plan.json", encoding="utf-8"))
RICE, EGG = "G08f8a849", "Gab7c8b3d"
SHORT = {v.get("short"): k for k, v in plan.items() if isinstance(v, dict)}
sku = lambda s: SHORT[s]
# 12-08 01:2x revision (user: "어떻게든 1000만원만 만들어 최대한 yeonsong2 잡아 보자"): keep selling through the evening
# with lean stock, because 19-24 h was our best block against yeonsong2 (+22.3만 vs +2.9만 on 12-07) and the close hour
# is not published; 10M holds at a 19:00 close either way (~8-10만 at cost left on the shelf then).
SLOW = [sku("총각김치 2kg"), sku("크리넥스 24롤"), sku("칼국수 3인")]
FRESH1 = [sku("흰우유 200mL 개별포장×24"), sku("소화가잘되는우유 24팩"), sku("그릭요거트 400g×2"), sku("삼겹살 500g")]
TARGETS = {
    "A": dict({RICE: 8, EGG: 3}, **{k: 1 for k in SLOW + FRESH1}),     # 12:00
    "B": {RICE: 6, EGG: 2},                                              # 17:00
    "C": dict({RICE: 4, EGG: 1}, **{k: 0 for k in SLOW}),               # 19:00
    "D": dict({RICE: 0, EGG: 0}, **{k: 0 for k in SLOW + FRESH1}),     # 21:00, then the price stage
}
# R = restore (12-08 19:0x, user: "마감 날짜 12월 14일 23시59분 그때로 생각하고 동작해 다시 사"): every target back to
# the plan as it was before stage A (owner-msgs/plan-before-78.json); products the agent added later keep their target.
_before = json.load(open(os.path.join(OUT, "plan-before-78.json"), encoding="utf-8"))
TARGETS["R"] = {k: int(v.get("target") or 0) for k, v in _before.items() if isinstance(v, dict) and k in plan
                and not (int(v.get("target") or 0) == 0 and int(plan[k].get("target") or 0) > 0)}   # keep agent-added ones
# the agent adds products by itself (12-08 18:11 it set 실큰두부 target 1 after 3 asks): stage D stops every product
TARGETS["D"].update({k: 0 for k, v in plan.items() if isinstance(v, dict) and int(v.get("target") or 0) > 0})
WHY = {
    "A": "Round 4는 오늘(12-14 월) 23:59에 닫힙니다. 낮 12시부터 재고를 가볍게 유지합니다. 밤까지는 계속 팔되 쌓아 두지 않습니다.",   # 12-12 22:5x: text for the 12-14 close (was the 12-08 demo-day text)
    "B": "재고 정리 2단계입니다. 쌀 6, 계란 2로 줄입니다.",
    "C": "재고 정리 3단계입니다. 쌀 4, 계란 1로 줄이고 총각김치·크리넥스·칼국수는 더 사지 않습니다.",
    "D": "재고 정리 4단계입니다. 이제 아무것도 사지 않습니다. 남은 재고만 팝니다.",
    "R": "마감이 12-14(월) 23:59로 확인되었습니다. 오늘 낮부터 하던 재고 정리를 멈추고 낮 12시 이전 목표로 되돌립니다. 가격과 매입 등급은 그대로입니다.",
    "final": "마지막 가격 단계입니다. 마감 전에 남은 재고를 모두 팔기 위해 가격을 원가보다 조금 높게(가장 비싼 원가 + 600원) 내립니다. 원가 아래로는 팔지 않습니다.",
    "price": "재고 정리 가격 단계입니다. 남은 재고를 마감 전에 팔기 위해 가격을 약 10% 내립니다. 원가 아래로는 내리지 않습니다.",
}


def item(k, p, **over):
    it = {f: p[f] for f in ("sku", "short", "words", "target", "price", "min_hours", "buy") if f in p}
    it.update(over)
    return it


items, notes = [], []
if STAGE in TARGETS:
    for k, t in TARGETS[STAGE].items():
        p = plan[k]
        over = {"target": t}
        if k == RICE and (p.get("buy") != ["B"] or p.get("min_hours")):   # the C floor rule may have turned C buying on
            over.update(buy=["B"], min_hours=0)
        if any(p.get(f) != v for f, v in over.items()):
            items.append(item(k, p, **over))
            notes.append(f"{p['short']} " + ", ".join(f"{f} {p.get(f)}->{v}" for f, v in over.items() if p.get(f) != v))
elif STAGE in ("price", "final"):   # final (12-14 23:00, the person: "23시 부터는 원가에서 조금 더 높게 해서 팔아버리자"): price = floor
    units = None
    for l in reversed(open("logs/react.jsonl", encoding="utf-8").read().splitlines()[-3000:]):
        if '"shop_ops_read"' not in l:
            continue
        try:
            units = json.loads(json.loads(l).get("observation") or "")["result"]["stock"]
            break
        except (ValueError, KeyError, TypeError):
            continue
    if units is None:
        sys.exit("no complete stock read in logs/react.jsonl")
    cost = {}
    for u in units:
        key = (u.get("sku"), u.get("grade"))
        cost[key] = max(cost.get(key, 0), int(u.get("cost") or 0))
    for k in sorted({s for s, _ in cost}):
        p = plan.get(k)
        if not p:
            continue
        new = dict(p["price"])
        for g, pr in p["price"].items():
            floor = int(math.ceil((cost.get((k, g), 0) + 600) / 100) * 100)
            cut = floor if STAGE == "final" else int(round(pr * 0.9, -2))
            new[g] = min(pr, max(cut, floor)) if (k, g) in cost else pr      # never raise a price
        if new != p["price"]:
            items.append(item(k, p, price=new))
            notes.append(f"{p['short']} " + " ".join(f"{g} {p['price'][g]:,}->{new[g]:,}" for g in new if new[g] != p["price"][g]))
else:
    sys.exit("stage must be A, B, C, D, R or price")

if not items:
    print("nothing to change for stage", STAGE)
    sys.exit(0)
chunks = [items[i:i + 5] for i in range(0, len(items), 5)]
for n, ch in enumerate(chunks, 1):
    names = ", ".join(x["short"] for x in ch)
    note = (f"write_note text: \"12-08 사장: 마감은 12-14 23:59. 재고 정리 취소, 목표를 12시 이전으로 되돌림 ({names}). 스스로 바꾸지 않는다.\"\n\n"
            if STAGE == "R" else f"write_note text: \"{time.strftime('%m-%d')} 사장: 재고 정리 {STAGE}단계 ({names}). 마감(12-14 23:59)까지 스스로 되돌리지 않는다.\"\n\n")
    msg = (f"사장입니다. 먼저 reply로 \"확인\" 한 줄만 답하세요. 그다음 write_plan을 한 번만 부르고, write_note를 한 번 부르세요. "
           f"다른 도구는 건드리지 말고 재시작도 하지 마세요. remove는 쓰지 마세요.\n\n"
           f"이유: {WHY[STAGE]}{f' ({n}/{len(chunks)})' if len(chunks) > 1 else ''}\n\n"
           f"write_plan items는 아래 {len(ch)}개입니다(값을 바꾸지 말고 그대로):\n{json.dumps(ch, ensure_ascii=False)}\n\n"
           + note +
           f"이 지시는 목표문보다 새 것입니다. 끝나면 평소 순서(포럼, 공급창, 매입)로 돌아가세요.")
    assert len(msg) <= 1500, f"message {n} is {len(msg)} chars"
    path = f"{OUT}/winddown-{STAGE}-{n}.txt"
    open(path, "w", encoding="utf-8").write(msg)
    print(path, len(msg), "chars")
print("changes:", "; ".join(notes))
