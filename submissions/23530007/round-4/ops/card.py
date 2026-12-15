#!/usr/bin/env python3
"""Keep the shop card's description true and useful: what sells, what we have, where we stand (card.json).

    .venv/bin/python ops/card.py            print the new description (no write)
    .venv/bin/python ops/card.py --write    write it into card.json (the kit reads card.json on every request)

Customers choose a shop from its name, card and stock count. The first line names the staples the market buys most
that we hold right now (short names), so a customer looking for eggs or kimchi sees them at once. No rank claim (user
11-25 20:30).
ops/watch.py (check_card) rewrites it every 30 minutes.
"""
import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

# short names for the staples customers ask for most (catalog names are long)
ALIAS = [("계란", r"(\d+)구", "계란 {}구"), ("총각김치", r"(\d+kg)", "총각김치 {}"), ("김치", r"(\d+kg)", "김치 {}"),
         ("실큰두부", None, "실큰두부"), ("연두부", None, "연두부"), ("두부", None, "두부"), ("쌈채소", None, "쌈채소"),
         ("콩나물", r"(\d+kg)", "콩나물 {}"), ("시금치", None, "시금치"), ("우유", r"(\d+)팩", "우유 {}팩"),
         ("두유", None, "두유"), ("가자미", None, "가자미"), ("고등어", None, "고등어"), ("사과", r"(\d+kg)", "사과 {}"),
         ("감귤", None, "감귤"), ("배", r"(\d+kg)", "배 {}"), ("쌀", r"(\d+kg)", "쌀 {}"), ("감자", r"(\d+kg)", "감자 {}"),
         ("양파", r"(\d+kg)", "양파 {}"), ("취나물", None, "취나물"), ("요거트", None, "그릭요거트"), ("라면", None, "라면"),
         ("생수", None, "생수")]

BODY = ("여러 가지를 한 번에 말씀하시면 목록을 드리고 주문서는 하나씩 드립니다(buy에는 가게 이름만). 등급과 남은 기한은 있는 그대로, "
        "값은 정가보다 쌉니다. 없는 것은 다음 장(20분마다)에 들여놓습니다.")


def short(name):
    for key, rx, fmt in ALIAS:
        if key in name:
            m = re.search(rx, name) if rx else None
            return fmt.format(m.group(1)) if m and "{}" in fmt else fmt.replace(" {}", "").replace("{}", "")
    return None


def describe(cfg, now=None):
    now = now or time.time()
    market_db.update(cfg)
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        names = {}
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("url"):
                names[S.norm_url(d["url"])] = d.get("name")
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        deals, sold = Counter(), Counter()
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (now - 24 * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            w = cfg["name"] if S.norm_url(d.get("shop")) in mine else names.get(S.norm_url(d.get("shop"))) or "?"
            deals[w] += 1
            if r["ts"] >= now - 6 * 3600:
                sold[d.get("sku") or d.get("item")] += 1
        shelf = {r["name"]: json.loads(r["stock"] or "{}") for r in db.execute(
            "select name, stock from shops where ts=(select max(ts) from shops)")}
    finally:
        db.close()
    ours = shelf.get(cfg["name"], {})
    items, seen = [], set()
    for sku, _n in sold.most_common():
        if not ours.get(sku):
            continue
        s = short((cat.get(sku) or ("",))[0])
        if s and s not in seen:
            seen.add(s)
            items.append(s)
        if len(items) >= 9:
            break
    tags = []                                            # 11-25 20:30 user: no rank claim in the card
    units = sum(ours.values())
    if units >= 100:
        tags.append(f"진열 {units // 10 * 10}개 이상")
    head = (f"[{' · '.join(tags)}] " if tags else "") + (" · ".join(items) + ". " if items else "")
    # 11-27 00:50 (user approved the exact text: "그 문안대로 둘 다 바꿔줘"): the owner's card text, when set, is used as is
    card_p = (json.loads((Path(__file__).resolve().parent / "params.json").read_text(encoding="utf-8")).get("card") or {})
    fixed = card_p.get("description")
    # 11-28 04:30 owner ("보증 붙이고 다 진행해줘"): while an appliance in card.appliance.skus is on our shelf, the card
    # leads with it (prefix), so customers with a broken appliance can find us; nothing is claimed without the unit
    ap_ = card_p.get("appliance") or {}
    if fixed and ap_.get("labels"):                       # 11-28 06:20: every appliance on the shelf, not only the fridge
        held_ = [ap_["labels"][k] for k in ap_["labels"] if not str(k).startswith("_") and ours.get(k)]
        if held_:
            fixed = "가전(72시간 보증, 등급은 답변에 그대로): " + " · ".join(held_) + ". " + fixed
    elif fixed and ap_.get("prefix") and any(ours.get(k) for k in ap_.get("skus") or []):
        fixed = ap_["prefix"] + fixed
    if fixed:
        return {"description": fixed, "items": items, "tags": tags, "deals_24h": dict(deals.most_common(3)), "units": units}
    return {"description": head + BODY, "items": items, "tags": tags, "deals_24h": dict(deals.most_common(3)), "units": units}


def write(cfg, desc):
    p = cfg["dir"] / "card.json"
    card = json.loads(p.read_text(encoding="utf-8"))
    if card.get("description") == desc:
        return False
    card["description"] = desc
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    out = describe(cfg)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if a.write:
        print("written" if write(cfg, out["description"]) else "unchanged")
