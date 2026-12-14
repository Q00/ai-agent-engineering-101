#!/usr/bin/env python3
"""Price-gap coupons (12-04, owner: '이렇게 불만이 있는 고객은 타케팅 해서, 다른 상품 구매시 그 차액만큼 할인쿠폰 제공한다는
안내하고 해당 룰 만들어. 고객db 활용해서.').

A customer who wrote that our price was too high, and who really bought from us (data/settle_state.json, never their word),
gets one coupon in data/care.json {kind: coupon, amount, from_sku, item, post, ts}: the gap between what they paid and the
lower of the market's six-hour median for that sku and grade and the lowest posted price, or 5% of what they paid when
neither exists; at most 2,000; one open coupon a customer (the larger stays), one in 7 days a customer, 10,000 a day in all.
A sale that already used a coupon gets no new one. tools/discounts applies it to the first pick of another product, never
under the floor; tools/carelines says it once on the next visit. Nothing is sent from here.

    python3 hq/coupons.py --dir <round-4> --issue WHO --sku SKU --post POST [--basis N]    (one, by hand)
    python3 hq/coupons.py --selftest
"""
import argparse, json, os, tempfile, time
from pathlib import Path

CAP, DAY_CAP, DAYS = 2000, 10000, 7


def gap(paid, basis):
    """What the coupon is worth: paid - basis, 5% of paid with no basis, never over CAP. 0 means an apology only."""
    g = int(paid - basis) if basis else int(paid * 0.05)
    return max(0, min(CAP, g))


def issue(care, sales, quotes, who, sku, post, now, basis=None, item=None, name_has=None):
    """-> (note or None, why). care: the whole care dict (changed in place); sales: settle_state sales; quotes: book quotes."""
    # settle_state sales carry the product name and no sku: matched by sku when there is one, else by a piece of the name
    mine = [s for s in sales if s.get("buyer") == who and (s.get("sku") == sku or (name_has and name_has in str(s.get("name") or "")))]
    if not mine: return None, "no settled sale of that sku to this name: no coupon"
    sale = max(mine, key=lambda s: float(s.get("ts") or 0))
    if any(q.get("from") == who and float(q.get("coupon") or 0) > 0 and abs(float(q.get("ts") or 0) - float(sale.get("ts") or 0)) < 900 for q in quotes):
        return None, "that sale already used a coupon: apology only"
    notes = care.setdefault(who, [])
    if any(n.get("kind") == "coupon" and now - float(n.get("ts") or 0) < DAYS * 86400 for n in notes):
        return None, "one coupon in 7 days a customer"
    today = sum(int(n.get("amount") or 0) for ns in care.values() for n in ns if n.get("kind") == "coupon" and now - float(n.get("ts") or 0) < 86400)
    amt = gap(float(sale.get("amount") or 0), basis)
    if amt <= 0: return None, "paid at or under the basis: apology only"
    if today + amt > DAY_CAP: return None, f"day cap {DAY_CAP:,} reached"
    note = {"ts": int(now), "kind": "coupon", "amount": amt, "from_sku": sku, "item": item or sale.get("name"), "post": post,
            "paid": int(sale.get("amount") or 0), "basis": basis, "grade": sale.get("grade")}
    notes.append(note)
    return note, "issued"


def selftest():
    S = [{"buyer": "p", "sku": "doen", "amount": 15466, "ts": 100, "grade": "B", "name": "된장"}]
    c = {}
    n, w = issue(c, S, [], "p", "doen", 1, 200, basis=14910); assert n and n["amount"] == 556, w                  # 15,466 - 14,910
    assert issue(c, S, [], "p", "doen", 2, 300, basis=14000)[0] is None                                          # 7 days
    assert issue({}, S, [], "q", "doen", 3, 200)[0] is None                                                      # no sale: none
    assert issue({}, [{"buyer": "k", "name": "(냉장) 다담 된장/청", "amount": 12169, "ts": 1, "grade": "C"}], [], "k", "G65142db1", 5, 2, name_has="다담")[0]["amount"] == 608
    assert gap(12169, None) == 608 and gap(30000, 1000) == CAP and gap(100, 200) == 0
    assert issue({}, S, [{"from": "p", "coupon": 556, "ts": 120}], "p", "doen", 4, 200)[0] is None               # used on that sale
    print("selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir"); ap.add_argument("--issue"); ap.add_argument("--sku"); ap.add_argument("--post")
    ap.add_argument("--basis", type=float); ap.add_argument("--name-has"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest: selftest()
    else:
        root = Path(a.dir); cp = root / "data" / "care.json"
        care = json.loads(cp.read_text(encoding="utf-8"))
        sales = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("sales") or []
        quotes = [json.loads(l) for l in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-6000:] if '"coupon"' in l]
        n, why = issue(care, sales, quotes, a.issue, a.sku, a.post, time.time(), a.basis, name_has=a.name_has)
        if n:
            t = cp.with_suffix(".tmp"); t.write_text(json.dumps(care, ensure_ascii=False), encoding="utf-8"); os.replace(t, cp)
        print(json.dumps({"who": a.issue, "result": why, "note": n}, ensure_ascii=False))
