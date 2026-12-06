#!/usr/bin/env python3
"""supply_recon.py: before each buy plan, our purchases in data/book.jsonl against the market ledger (diagnosis 11-30, owner's
'상품 병목이 생기지 않도록 꾸준히 관리'). Same comparison as the branch manager's read-only tools/cand_supply, by transaction hash:
a purchase in our book the ledger does not have, one the ledger has that our book does not, or a hash twice. Any of them
writes hq/buy_hold.json and an incident; marketing_prices.py then plans nothing until the owner (or HQ, after a look) removes
the file. Only the stretch the ledger was read over counts, and the last 5 minutes are left out (the ledger lags a little).

  python3 supply_recon.py --dir <round-4>        one check, prints the result
  python3 supply_recon.py --selftest
"""
import json, re, sys, time, urllib.request
from collections import Counter
from pathlib import Path

LAG = 300


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-recon"}), timeout=30) as r:
        return json.load(r)


def compare(ledger, book, ours, t0, t1):
    """Pure. ledger: market rows; book: our book rows; ours: our shop names/URLs. Counts supply in [t0, t1)."""
    m = Counter(str((r.get("data") or {}).get("tx_hash") or "").lower() for r in ledger
                if r.get("kind") == "supply" and (r.get("data") or {}).get("shop") in ours and t0 <= float(r.get("ts") or 0) < t1)
    b = Counter(str(x.get("tx_hash") or "").lower() for x in book
                if x.get("type") == "supply" and x.get("status") == "bought" and t0 <= float(x.get("ts") or 0) < t1)
    # 12-03 00:20 false hold (the 09:55 kind again): 0xf0e2... was in our book at 1796196222 (whole seconds) and the stretch began
    # at 1796196222.x. A hash in the stretch on one side is matched against every row read on the other side, not only the
    # stretch: a payment with no record anywhere still holds buying.
    all_m = {str((r.get("data") or {}).get("tx_hash") or "").lower() for r in ledger if r.get("kind") == "supply" and (r.get("data") or {}).get("shop") in ours}
    all_b = {str(x.get("tx_hash") or "").lower() for x in book if x.get("type") == "supply" and x.get("status") == "bought"}
    return {"market": sum(m.values()), "book": sum(b.values()),
            "book_only": sorted(h for h in b if h and h not in all_m), "market_only": sorted(h for h in m if h and h not in all_b),
            "duplicates": sorted(h for h, n in (m + b).items() if h and (m[h] > 1 or b[h] > 1)),
            "no_hash": b.get("", 0) + m.get("", 0)}


def unrecorded(root, known):
    """Hashes in the payments_sent lists of logs/react.jsonl (the last 3000 lines) that `known` does not hold."""
    out = []
    try:
        for line in (Path(root) / "logs" / "react.jsonl").read_text(encoding="utf-8").splitlines()[-3000:]:
            if "payments_sent" not in line: continue
            try: ob = json.loads(json.loads(line).get("observation") or "{}")
            except (ValueError, TypeError): continue
            out += [h for h in (str(p.get("tx_hash") or "").lower() for p in ob.get("payments_sent") or []) if h and h not in known]
    except OSError:
        pass
    return sorted(set(out))


def run(root, now=None, market="https://market.ourolabs.ai"):
    root, now = Path(root), now or time.time()
    try:
        after = int(json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("after", 0)) - 3000
        rows = []
        for _ in range(12):
            d = get(f"{market}/api/ledger?after={after}")
            if not d: break
            rows += d; after = d[-1]["seq"]
            if len(d) < 500: break
        st = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8"))
        ours = set(st.get("urls") or []) | {"아마-ZONE"}
        # shortcut: the book's last 6,000 lines (about 113 h on 11-30) against a ledger stretch of about 12 h; if the book grows
        # much faster, 'market only' could show up falsely: read by time then
        text = (root / "data" / "book.jsonl").read_text(encoding="utf-8")
        book = [json.loads(l) for l in text.splitlines()[-6000:] if '"supply"' in l]
        # 12-06 17:20 false hold: a 12-04 payment (0x8a59...) still in react.jsonl's last 3000 lines had left the book's last
        # 6000; a payment is 'recorded' if its hash is anywhere in the book
        every = {h.lower() for h in re.findall(r"0x[0-9a-fA-F]{64}", text)}
    except Exception as e:                                  # cannot read: say so, hold nothing (the plan has its own guards)
        return {"ok": None, "why": f"{type(e).__name__}: {str(e)[:100]}"}
    if not rows: return {"ok": None, "why": "no ledger rows"}
    # 11-30 09:55 false hold: the first ledger row read (01:42:25.9) was in, our book's line for it (01:42:25.1) was just out.
    # Both edges of the stretch are trimmed: the first 2 minutes like the last 5.
    t0, t1 = min(float(r.get("ts") or now) for r in rows) + 120, now - LAG
    res = dict(compare(rows, book, ours, t0, t1), t0=int(t0), t1=int(t1))
    # A payment the kit sent before a tool was killed (forge_runner's 180 s limit; 11-30 00:05, 8 payments) may be written
    # nowhere else: its 'payments_sent' list in logs/react.jsonl must each be in our book or in the ledger.
    led = {str((r.get("data") or {}).get("tx_hash") or "").lower() for r in rows if r.get("kind") == "supply"}
    res["unrecorded_payments"] = unrecorded(root, every | led)
    res["ok"] = not (res["book_only"] or res["market_only"] or res["duplicates"] or res["unrecorded_payments"])
    if not res["ok"]:
        why = (f'매입 대사 불일치: 장부만 {len(res["book_only"])}, 원장만 {len(res["market_only"])}, 중복 {len(res["duplicates"])}, '
               f'기록 없는 송금 {len(res["unrecorded_payments"])}')
        (root / "hq" / "buy_hold.json").write_text(json.dumps({"ts": int(now), "why": why, "detail": res}, ensure_ascii=False), encoding="utf-8")
        with open(root / "hq" / "incidents.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "kind": "supply_recon",
                                "what": why, "action": "buy plan held (hq/buy_hold.json)", "result": "owner to look"}, ensure_ascii=False) + "\n")
    return res


def selftest():
    L = [{"kind": "supply", "ts": 10, "data": {"shop": "아마-ZONE", "tx_hash": "0xA"}},
         {"kind": "supply", "ts": 20, "data": {"shop": "남의가게", "tx_hash": "0xZ"}},
         {"kind": "supply", "ts": 30, "data": {"shop": "아마-ZONE", "tx_hash": "0xB"}}]
    B = [{"type": "supply", "status": "bought", "ts": 10, "tx_hash": "0xa"}, {"type": "supply", "status": "bought", "ts": 30, "tx_hash": "0xB"},
         {"type": "supply", "status": None, "ts": 35, "tx_hash": None}]
    r = compare(L, B, {"아마-ZONE"}, 0, 100)
    assert r["market"] == 2 and r["book"] == 2 and not r["book_only"] and not r["market_only"] and not r["duplicates"], r
    r = compare(L, B + [{"type": "supply", "status": "bought", "ts": 40, "tx_hash": "0xC"}, {"type": "supply", "status": "bought", "ts": 41, "tx_hash": "0xB"}], {"아마-ZONE"}, 0, 100)
    assert r["book_only"] == ["0xc"] and r["duplicates"] == ["0xb"], r          # paid twice for one hash; a payment the market never saw
    assert compare(L, [], {"아마-ZONE"}, 0, 15)["market_only"] == ["0xa"]       # the market took money our book does not know
    assert compare(L, B, {"아마-ZONE"}, 0, 5) == {"market": 0, "book": 0, "book_only": [], "market_only": [], "duplicates": [], "no_hash": 0}
    edge = [{"kind": "supply", "ts": 100.9, "data": {"shop": "아마-ZONE", "tx_hash": "0xE"}}]
    assert compare(edge, [{"type": "supply", "status": "bought", "ts": 100.1, "tx_hash": "0xE"}], {"아마-ZONE"}, 100.9, 999)["market_only"] == []   # the 09:55 and 12-03 00:20 case
    assert compare(edge, [{"type": "supply", "status": "bought", "ts": 100.1, "tx_hash": "0xE"}], {"아마-ZONE"}, 100.9 + 120, 999)["market_only"] == []   # trimmed
    assert compare(edge, [{"type": "supply", "status": "paid_unconfirmed", "ts": 100.1, "tx_hash": "0xE"}], {"아마-ZONE"}, 100.9, 999)["market_only"] == ["0xe"]   # no 'bought' row anywhere: still held
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "logs").mkdir()
        (Path(td) / "logs" / "react.jsonl").write_text(json.dumps({"observation": json.dumps({"payments_sent": [{"tx_hash": "0x" + "a" * 64}, {"tx_hash": "0x" + "b" * 64}]})}) + "\n")
        assert unrecorded(td, {"0x" + "a" * 64}) == ["0x" + "b" * 64]
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv: selftest()
    elif "--dir" in sys.argv: print(json.dumps(run(sys.argv[sys.argv.index("--dir") + 1]), ensure_ascii=False)[:600])
