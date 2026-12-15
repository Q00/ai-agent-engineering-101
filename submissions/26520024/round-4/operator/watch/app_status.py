"""Writes the mini app page's numbers from the shop's own files, every minute. Read-only on the shop.

    python3 watch/app_status.py                  # loop: round-4/app/status.json and round-4/app/owner-<code>.json
    python3 watch/app_status.py --once

status.json is for everyone who opens the app: the shelf (name, grade, ask, units, hours left) and the board rank.
owner-<code>.json holds the owner's numbers (profit, refill targets, price floors, model cost). The code is in
round-4/.kit/owner.key (made here once; .kit/ is never committed); the page asks for it and nobody can fetch the file
without it. Neither file changes anything in the shop."""
import json, os, secrets, sys, time, collections, urllib.request
from pathlib import Path

W = Path(__file__).resolve().parent.parent
OFF = 413                                            # the market clock runs this many seconds ahead of the server
SHORT = {"G08f8a849": "새청무 쌀 5kg", "G180066f2": "군산 칼국수 3인 세트", "G02f9f99c": "총각김치 2kg",
         "Ge7c7a1f6": "크리넥스 화장지 24롤", "G045659e8": "손질 가자미 1.4kg", "G6e208aec": "삼겹살 구이용 500g",
         "G15877e57": "휴지통 세트 2P", "G3c4127d8": "햅쌀 2kg", "G00c60e91": "코나 커피 12개입",
         "G31c40343": "지리멸치 150g×2"}


def load(p, d=None):
    try:
        return json.loads((W / p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def put(path, doc):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def owner_code():
    f = W / "round-4/.kit/owner.key"
    if not f.exists():
        f.parent.mkdir(exist_ok=True)
        f.write_text("".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10)) + "\n")
        os.chmod(f, 0o600)
    return f.read_text().strip()


def main():
    app = W / "round-4/app"
    books, prices, st = load("state/books.json", {}), load("round-4/prices.json", {}), load("state/brief.json", {})
    usage, budget = load("state/usage.json", {}), load("state/budget.json", {})
    units, sold, expired = books.get("units", {}), books.get("sold", {}), books.get("expired", {})
    shelf = collections.OrderedDict()
    for sku, us in (prices.get("by_sku") or {}).items():
        for uid, v in us.items():
            if uid in sold or uid in expired or uid not in units or not isinstance(v.get("ask"), (int, float)):
                continue
            row = shelf.setdefault(sku, {"sku": sku, "name": SHORT.get(sku) or v.get("name", sku)[:24],
                                         "full": v.get("name", ""), "food": bool(v.get("food")), "grades": {}})
            g = row["grades"].setdefault(v.get("grade") or "?", {"ask": int(v["ask"]), "units": 0, "hours_left": None})
            g["units"] += 1
            g["ask"] = min(g["ask"], int(v["ask"]))
            if v.get("hours_left") is not None:
                g["hours_left"] = min(x for x in (g["hours_left"], v["hours_left"]) if x is not None)
    doc = {"at": int(time.time()), "shop": {"name": "정직한 Daintlab마트",
                                           "intro": "등급과 남은 기한을 먼저 말씀드리고, 첫 답에 서명된 결제서를 드립니다."},
           "shelf": [dict(r, grades=[dict(v, grade=g) for g, v in sorted(r["grades"].items())]) for r in shelf.values()]}
    try:
        board = json.load(urllib.request.urlopen("https://market.ourolabs.ai/api/board", timeout=15))["shops"]
        doc["shop"]["rank"] = next((r["rank"] for r in board if r["name"] == doc["shop"]["name"]), None)
        doc["shop"]["shops"] = len(board)
    except Exception:
        pass
    if True:
        day = collections.OrderedDict()
        for uid, s in sorted(sold.items(), key=lambda kv: kv[1]["ts"]):
            d = time.strftime("%m-%d", time.localtime(s["ts"] + OFF))
            x = day.setdefault(d, {"day": d, "sold": 0, "profit": 0})
            x["sold"] += 1
            x["profit"] += int(s["amount"] - s.get("fee", 0) - ((units.get(uid) or {}).get("cost") or 0))
        rev = sum(s["amount"] for s in sold.values())
        fee = sum(s.get("fee", 0) for s in sold.values())
        cost = sum((u.get("cost") or 0) for u in units.values())
        have = collections.Counter(u["sku"] for i, u in units.items() if i not in sold and i not in expired)
        notes = {}
        own = {
            "net": int(rev - fee - cost - (books.get("storage") or 0)), "revenue": int(rev), "sold": len(sold),
            "expired": len(expired), "stock": sum(have.values()), "days": list(day.values())[-7:],
            "usage": {"usd": round(sum(float(m.get("usd") or 0) for m in ((usage or {}).get(time.strftime("%Y-%m-%d")) or {}).values()
                                       if isinstance(m, dict)), 1), "budget": (budget or {}).get("day_usd")},
            "refill": [{"sku": t["sku"], "name": SHORT.get(t["sku"], t["sku"]), "keep": t["keep"], "have": have.get(t["sku"], 0),
                        "note": notes.get(t["sku"], "")} for t in (st.get("refill") or []) if t.get("keep")],
            "floors": {SHORT.get(k, k): v for k, v in (st.get("ask_floor") or {}).items()}}
    put(app / "status.json", doc)
    code = owner_code()
    for old in app.glob("owner-*.json"):               # a changed code leaves no old file behind
        if old.name != f"owner-{code}.json":
            old.unlink()
    put(app / f"owner-{code}.json", own)


if __name__ == "__main__":
    while True:
        try:
            main()
        except Exception as e:                           # a half-written shop file: try again next minute
            print(time.strftime("%H:%M:%S"), type(e).__name__, e, flush=True)
        if "--once" in sys.argv:
            break
        time.sleep(60)
