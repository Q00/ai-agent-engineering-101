"""deal_trace (read only): one customer's whole trail with the shop, in time order, as one JSON file under hq/deal_trace/.

  ① talk   data/visits.jsonl: what they asked and what we answered (haggle turns included)
  ② quote  data/book.jsonl: quote, reservation and jwt lines; the jwt payload decoded, its signature left as it is
  ③ ledger the public market ledger: their order and our settle lines (order, amount, tx_hash)

12-01, 점검 S4: raw material for the owner to pick a real deal (haggle -> checkout -> settle) for week 13. It writes no
contract, mandate, payment, settlement or refund, and reads no key, wallet or app code.

  python3 hq/deal_trace.py --dir <round-4> --who 김진원-cca4      one customer (or --order o-...)
  python3 hq/deal_trace.py --dir <round-4> --candidates          deals that had a haggle and ended in a sale
  python3 hq/deal_trace.py --dir <round-4> --selftest
"""
import argparse, base64, json, time
from pathlib import Path
import httpx

MARKET = "https://market.ourolabs.ai"


def jl(p):
    out = []
    try:
        for l in open(p, encoding="utf-8"):
            try: out.append(json.loads(l))
            except ValueError: pass
    except OSError: pass
    return out


def payload(jwt):
    try:
        b = jwt.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
    except (IndexError, ValueError): return None


def ledger(after):
    r = httpx.get(MARKET + "/api/ledger", params={"after": after}, timeout=20); r.raise_for_status()
    return r.json()


def seq_at(ts):
    """The ledger seq just before time ts, by bisection on ?after=seq (each page is the 500 lines after it)."""
    top = ledger(-1)[-1]["seq"]; lo, hi = 0, top
    while hi - lo > 400:
        mid = (lo + hi) // 2; page = ledger(mid)
        if page and page[0]["ts"] < ts: lo = mid
        else: hi = mid
    return lo


def ledger_lines(who, t0, t1, ours):
    """Their order lines and our settle lines between t0 and t1. A settle is ours if its shop is our name or one of our URLs."""
    out, after = [], seq_at(t0)
    while True:
        page = ledger(after)
        if not page: break
        for e in page:
            d = e.get("data") or {}
            if e.get("kind") in ("order", "settle") and d.get("buyer") == who and (e["kind"] == "order" or d.get("shop") in ours):
                out.append({"seq": e["seq"], "ts": e["ts"], "kind": e["kind"], "order": d.get("order"), "item": d.get("item"),
                            "unit": d.get("unit"), "grade": d.get("grade"), "amount": d.get("amount"), "tx_hash": d.get("tx_hash"),
                            "checkout_hash": d.get("checkout_hash")})
        after = page[-1]["seq"]
        if page[-1]["ts"] > t1 or len(page) < 2: break
    settled = {x["order"] for x in out if x["kind"] == "settle"}
    return [x for x in out if x["kind"] == "settle" or x["order"] in settled]   # an order with no settle of ours was another shop's


def trace(root, who=None, order=None):
    root = Path(root); book = jl(root / "data" / "book.jsonl")
    st = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8"))
    ours = set(st.get("urls") or []) | {"아마-ZONE"}
    if order and not who:
        who = next((x.get("sale", {}).get("buyer") for x in book if x.get("order") == order), None)
        assert who, f"{order} is not in book.jsonl; give --who"
    talk = [{"ts": x["ts"], "step": "talk", "task": x.get("task"), "intent": x.get("intent"), "result": x.get("result"),
             "them": x.get("text"), "us": x.get("reply"), "picks": x.get("picks")} for x in jl(root / "data" / "visits.jsonl") if x.get("from") == who]
    quotes = [x for x in book if x.get("type") == "quote" and x.get("from") == who]
    qids = {q["quote_id"] for q in quotes}
    tasks = {q.get("task") for q in quotes}
    rows = [dict(ts=q["ts"], step="quote", **{k: q.get(k) for k in ("quote_id", "sku", "unit", "price", "haggle_pct", "expires_at", "task")}) for q in quotes]
    rows += [{"ts": x["ts"], "step": "haggle", "task": x.get("task"), "pct": x.get("pct")} for x in book if x.get("type") == "haggle" and x.get("task") in tasks]
    rows += [{"ts": x["ts"], "step": "jwt", "quote_id": x["quote_id"], "payload": payload(x.get("jwt", "")), "jwt": x.get("jwt")}
             for x in book if x.get("type") == "jwt" and x.get("quote_id") in qids]
    t = [r["ts"] for r in talk + rows]
    led = ledger_lines(who, min(t) - 60, max(t) + 3600, ours) if t else []
    if order: led = [x for x in led if x["order"] == order] or led
    trail = sorted(talk + rows + [dict(x, step="ledger_" + x["kind"]) for x in led], key=lambda r: r["ts"])
    for r in trail: r["at"] = time.strftime("%m-%d %H:%M:%S", time.localtime(r["ts"]))
    return {"who": who, "order": order, "made": int(time.time()), "counts": {"talk": len(talk), "quote_lines": len(rows), "ledger": len(led)}, "trail": trail}


def candidates(root, n=3):
    """Customers who asked for a discount (a haggle intent) and later bought from us: name, item, price, order."""
    root = Path(root); visits = jl(root / "data" / "visits.jsonl")
    sales = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("sales") or []
    out = []
    for h in sorted((x for x in visits if x.get("intent") == "haggle"), key=lambda x: -x["ts"]):
        s = next((s for s in sorted(sales, key=lambda s: s["ts"]) if s.get("buyer") == h.get("from") and 0 <= s["ts"] - h["ts"] <= 3600), None)
        if s and all(c["who"] != h["from"] for c in out):
            out.append({"who": h["from"], "haggle_at": h["ts"], "asked": (h.get("text") or "")[:120], "item": s.get("name"), "grade": s.get("grade"), "price": s.get("amount"), "sold_at": s["ts"]})
        if len(out) >= n: break
    for c in out:   # the order id and tx come from the ledger
        led = [x for x in ledger_lines(c["who"], c["haggle_at"] - 60, c["sold_at"] + 60, set(json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("urls") or []) | {"아마-ZONE"}) if x["kind"] == "settle"]
        hit = next((x for x in led if x["amount"] == c["price"]), None)
        c["order"], c["tx_hash"] = (hit or {}).get("order"), (hit or {}).get("tx_hash")
    return out


def selftest(root):
    root = Path(root); visits = jl(root / "data" / "visits.jsonl")
    sales = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("sales") or []
    buyers = {s["buyer"] for s in sales[-40:]}
    quoted = [x["from"] for x in visits[::-1] if x.get("result") == "quoted"]
    done = next(w for w in quoted if w in buyers); only = next(w for w in quoted if w not in {s["buyer"] for s in sales})
    a, b = trace(root, done), trace(root, only)
    steps = lambda r: {x["step"] for x in r["trail"]}
    assert {"talk", "quote", "jwt", "ledger_settle"} <= steps(a), (done, steps(a))
    assert {"talk", "quote"} <= steps(b) and "ledger_settle" not in steps(b), (only, steps(b))
    j = next(x for x in a["trail"] if x["step"] == "jwt"); assert j["payload"] and j["payload"].get("price"), j
    s = next(x for x in a["trail"] if x["step"] == "ledger_settle"); assert s["order"] and s["tx_hash"], s
    print("selftest ok:", done, a["counts"], "|", only, b["counts"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--who"); ap.add_argument("--order")
    ap.add_argument("--candidates", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest: selftest(a.dir)
    elif a.candidates: print(json.dumps(candidates(a.dir), ensure_ascii=False, indent=1))
    else:
        r = trace(a.dir, a.who, a.order); d = Path(a.dir) / "hq" / "deal_trace"; d.mkdir(exist_ok=True)
        f = d / f"{(r['who'] or 'x')}-{a.order or 'all'}.json"; f.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f, r["counts"])
