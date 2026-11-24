"""Customer book: what each customer told us (said) and what the public ledger shows they bought here (verified).

actions
  recall   {name}                      one customer's card: said facts, purchases, breaks, refunds, an opener line
  remember {name, household, budget, needs_by, likes, avoid, note}   facts the customer said (only what they said)
  sync     {max_pages}                 read new ledger rows: our shop's settle and broken entries go into the book
  due      {}                          regulars whose usual item is about to run out (for one follow-up)
"""
import json, pathlib, time, httpx

M = "https://market.ourolabs.ai"
BOOK = "state/customers.json"
REFUNDS = "state/refunds.json"
MAX_NOTES = 20


def load(p):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"seq": None, "customers": {}}


def save(p, book):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")


def entry(book, name):
    return book["customers"].setdefault(name, {"said": {}, "notes": [], "buys": [], "breaks": [], "first_seen": time.time()})


def fold(book, rows, me):
    """Our shop's settle and broken rows, by buyer name. Skips rows already folded."""
    n = 0
    for e in rows:
        d = e.get("data") or {}
        if e.get("round") != 4 or d.get("shop") != me:
            continue
        c = entry(book, d.get("buyer") or "?")
        if e["kind"] == "settle" and not any(b["order"] == d.get("order") for b in c["buys"]):
            c["buys"].append({"order": d.get("order"), "sku": d.get("sku"), "name": d.get("name"), "price": d.get("amount"),
                              "grade": d.get("grade"), "warranty_hours": d.get("warranty_hours"), "ts": e["ts"],
                              "tx": d.get("tx_hash"), "seq": e["seq"]})
            n += 1
        elif e["kind"] == "broken" and not any(b["order"] == d.get("order") for b in c["breaks"]):
            c["breaks"].append({"order": d.get("order"), "hours_after_sale": d.get("hours_after_sale"),
                                "warranty_hours": d.get("warranty_hours"), "ts": e["ts"]})
            n += 1
    return n


def sync(book, max_pages):
    top = (httpx.get(f"{M}/api/ledger", params={"after": -1}, timeout=30).json() or [{"seq": 0}])[-1]["seq"]
    after = book["seq"] if book["seq"] is not None else max(top - 500 * max_pages, 0)
    rows = []
    for _ in range(max_pages):
        page = httpx.get(f"{M}/api/ledger", params={"after": after}, timeout=60).json()
        if not page:
            break
        rows += page
        after = page[-1]["seq"]
        if after >= top:
            break
    return rows, after


def card(name, c, refunds, now):
    buys = sorted(c["buys"], key=lambda b: b["ts"])
    orders = {b["order"] for b in buys}
    out = {"name": name, "said": c["said"], "notes": c["notes"][-5:], "visits": len(buys),
           "spent": sum(int(b["price"] or 0) for b in buys),
           "last_buys": [{k: b[k] for k in ("name", "price", "grade", "order")} | {"hours_ago": round((now - b["ts"]) / 3600, 1)}
                         for b in buys[-3:]],
           "breaks": c["breaks"][-3:],
           "refunded": [o for o in refunds if o in orders],
           "verified": bool(buys)}
    if c["breaks"] and not all(b["order"] in refunds for b in c["breaks"]):
        out["opener"] = "지난번 물건이 고장 났던 기록이 있습니다. 먼저 사과하고 환불이나 교환을 확인하세요."
    elif buys:
        out["opener"] = f"지난번 {buys[-1]['name']}은 괜찮으셨어요?"
    else:
        out["opener"] = "처음 오신 손님: 몇 식구인지, 언제까지 쓰실지 묻기."
    return out


def due(book, now):
    """An item bought at least twice is due when the time since the last buy reaches 80% of the usual gap."""
    out = []
    for name, c in book["customers"].items():
        by = {}
        for b in sorted(c["buys"], key=lambda b: b["ts"]):
            by.setdefault(b["sku"], []).append(b)
        for sku, bs in by.items():
            if len(bs) < 2:
                continue
            gaps = [y["ts"] - x["ts"] for x, y in zip(bs, bs[1:])]
            gap = sum(gaps) / len(gaps)
            since = now - bs[-1]["ts"]
            if since >= 0.8 * gap:
                out.append({"name": name, "sku": sku, "item": bs[-1]["name"], "usual_gap_h": round(gap / 3600, 1),
                            "since_h": round(since / 3600, 1), "last_price": bs[-1]["price"]})
    return sorted(out, key=lambda x: x["since_h"] / max(x["usual_gap_h"], 0.1), reverse=True)[:20]


def run(args, kit):
    p = pathlib.Path("state/customers.test.json" if kit.testing else BOOK)
    book = load(p)
    refunds = json.loads(pathlib.Path(REFUNDS).read_text()) if pathlib.Path(REFUNDS).exists() else {}
    act, now = args.get("action", "recall"), float(args.get("now") or time.time()) if kit.testing else time.time()
    me = args.get("shop_url") if kit.testing and args.get("shop_url") else kit.shop_url
    if act == "sync":
        if kit.testing and "rows" in args:
            rows, last = args["rows"], max([r["seq"] for r in args["rows"]] or [book["seq"] or 0])
        else:
            rows, last = sync(book, int(args.get("max_pages", 20)))
        n = fold(book, rows, me)
        book["seq"] = last
        save(p, book)
        return {"ok": True, "read": len(rows), "added": n, "seq": last, "customers": len(book["customers"])}
    if act == "due":
        return {"ok": True, "due": due(book, now)}
    name = str(args.get("name") or "").strip()[:60]
    if not name:
        return {"ok": False, "why": "give the customer's name (claimed_from, or the buyer name on the ledger)"}
    if act == "remember":
        c = entry(book, name)
        for k in ("household", "budget", "needs_by", "likes", "avoid", "neighbourhood"):
            if args.get(k) not in (None, "", []):
                c["said"][k] = args[k] if not isinstance(args[k], str) else args[k][:200]
        if args.get("note"):
            c["notes"] = (c["notes"] + [{"ts": now, "text": str(args["note"])[:200]}])[-MAX_NOTES:]
        c["last_seen"] = now
        save(p, book)
        return {"ok": True, "saved": c["said"], "notes": len(c["notes"])}
    if act == "recall":
        c = book["customers"].get(name)
        if not c:
            return {"ok": True, "known": False, "name": name, "opener": "처음 오신 손님: 몇 식구인지, 언제까지 쓰실지 묻기."}
        return dict(card(name, c, refunds, now), ok=True, known=True,
                    caution="said facts are what the customer told us; only ledger purchases (verified) count for any benefit")
    return {"ok": False, "why": f"unknown action {act!r}: recall, remember, sync, due"}
