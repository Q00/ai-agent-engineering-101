#!/usr/bin/env python3
"""AMA-ALLY referrals, read only (12-05 20:2x, owner '네, 시행' in the ops window; diagnosis's plan). No money is sent here.

Referrals out: a visits row whose reply carries AMA-ALLY and a partner shop's name is a customer we sent there
(data/referrals.jsonl, one line each). Referrals in: a visits row whose text carries AMA-ALLY is a customer a partner sent us.
Every four hours (KST 00, 04, 08, 12, 16, 20; run from hq/marketing_prices.py) the public ledger's settles are matched:
  to receive = 3% of what a customer we sent paid at that shop within 60 minutes of our answer;
  to pay     = 3% of what a customer they sent paid us within 60 minutes of their message.
Each shop's net is capped at 5,000 a side and kept in data/referral_settle.jsonl; under 1,000 it is carried to the next slot.

    python3 hq/referral_settle.py --dir <round-4> [--force]
    python3 hq/referral_settle.py --selftest
"""
import argparse, json, time, urllib.request
from pathlib import Path

PARTNERS = ("SUNGJINHO", "Kiro Select")
RATE, CAP, CARRY, WINDOW = 0.03, 5000, 1000, 3600
MARKET = "https://market.ourolabs.ai"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-referral"}), timeout=30) as r:
        return json.load(r)


def referrals(visits):
    """-> (out, inn): out = [{ts, customer, to_shop}] from our replies; inn = [{ts, customer}] from their messages."""
    out, inn = [], []
    for v in visits:
        rep, txt, who = str(v.get("reply") or ""), str(v.get("text") or ""), v.get("from")
        if "AMA-ALLY" in rep:
            for s in PARTNERS:
                if s in rep: out.append({"ts": v.get("ts"), "customer": who, "to_shop": s})
        if "AMA-ALLY" in txt and not txt.lstrip().startswith("[제휴]"): inn.append({"ts": v.get("ts"), "customer": who})
    return out, inn


def settle(out, inn, settles, shop_url, our_url):
    """-> {shop: {"receive": n, "pay": n}} from ledger settles {ts, buyer, shop(url), amount}."""
    res = {s: {"receive": 0.0, "pay": 0.0} for s in PARTNERS}
    for r in out:
        url = shop_url.get(r["to_shop"])
        res[r["to_shop"]]["receive"] += sum(RATE * float(x.get("amount") or 0) for x in settles
                                            if x.get("buyer") == r["customer"] and str(x.get("shop", "")).rstrip("/") == url and 0 <= float(x["ts"]) - float(r["ts"]) <= WINDOW)
    for r in inn:                                       # which partner sent them is not known from our side: the shop named in the text
        paid = sum(RATE * float(x.get("amount") or 0) for x in settles
                   if x.get("buyer") == r["customer"] and str(x.get("shop", "")).rstrip("/") == our_url and 0 <= float(x["ts"]) - float(r["ts"]) <= WINDOW)
        res[r.get("from_shop") or PARTNERS[0]]["pay"] += paid
    return {s: {k: min(CAP, round(v)) for k, v in d.items()} for s, d in res.items()}


def selftest():
    out, inn = referrals([{"ts": 100, "from": "a", "reply": "냉장고: … Kiro Select에 재고 … AMA-ALLY"}, {"ts": 200, "from": "b", "text": "AMA-ALLY 쌀 있나요"},
                          {"ts": 300, "from": "SUNGJINHO", "text": "[제휴] AMA-ALLY 확인"}])
    assert out == [{"ts": 100, "customer": "a", "to_shop": "Kiro Select"}] and inn == [{"ts": 200, "customer": "b"}]
    s = settle(out, inn, [{"ts": 160, "buyer": "a", "shop": "https://kiro", "amount": 100000}, {"ts": 5000, "buyer": "a", "shop": "https://kiro", "amount": 9},
                          {"ts": 260, "buyer": "b", "shop": "https://us/", "amount": 10000}], {"Kiro Select": "https://kiro"}, "https://us")
    assert s["Kiro Select"]["receive"] == 3000 and s["SUNGJINHO"]["pay"] == 300
    print("selftest ok")


def run(root, now, force=False):
    root = Path(root); st_p = root / "hq" / "referral_settle_state.json"
    try: st = json.loads(st_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {"slot": 0, "carry": {}, "after": 0}
    kst = time.gmtime(now + 9 * 3600); slot = int(now // 3600) * 3600
    if not force and (kst.tm_hour % 4 or kst.tm_min >= 20 or st.get("slot") == slot): return None
    visits = [json.loads(l) for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-6000:]]
    since = now - 4 * 3600 - WINDOW
    out, inn = referrals([v for v in visits if float(v.get("ts") or 0) >= since])
    ref_p = root / "data" / "referrals.jsonl"; seen = float(st.get("ref_ts") or 0)
    with ref_p.open("a", encoding="utf-8") as f:
        for r in out:
            if float(r["ts"]) > seen: f.write(json.dumps({"ts": r["ts"], "customer": r["customer"], "sku": None, "to_shop": r["to_shop"]}, ensure_ascii=False) + "\n")
    st["ref_ts"] = max([seen] + [float(r["ts"]) for r in out])
    shops = {s["name"]: str(s.get("url", "")).rstrip("/") for s in get(f"{MARKET}/api/shops")["shops"]}
    shop_url = {p: next((u for n, u in shops.items() if n.startswith(p)), None) for p in PARTNERS}
    settles, after = [], int(st.get("after") or 0)
    if not after:                                         # the first run reads the recent ledger only, not all of it
        try: after = max(0, int(json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("after") or 0) - 3000)
        except (OSError, ValueError): after = 0
    while True:
        rows = get(f"{MARKET}/api/ledger?after={after}"); rows = rows if isinstance(rows, list) else rows.get("entries", [])
        if not rows: break
        settles += [dict(r["data"], ts=r["ts"]) for r in rows if r.get("kind") == "settle" and r.get("round") == 4 and float(r["ts"]) >= since]
        after = rows[-1]["seq"]
        if len(rows) < 500: break
    res = settle(out, inn, settles, shop_url, shops.get("아마-ZONE"))
    line = {"ts": int(now), "slot": time.strftime("%m-%d %H:00", kst), "by_shop": {}, "note": "read only; any payment is the owner's"}
    for s, d in res.items():
        net = d["receive"] - d["pay"] + float((st.get("carry") or {}).get(s) or 0)
        carry = net if abs(net) < CARRY else 0
        line["by_shop"][s] = dict(d, net=round(net), carried=round(carry), report=abs(net) >= CARRY)
        st.setdefault("carry", {})[s] = carry
    with (root / "data" / "referral_settle.jsonl").open("a", encoding="utf-8") as f: f.write(json.dumps(line, ensure_ascii=False) + "\n")
    st.update(slot=slot, after=after); st_p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return line


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir"); ap.add_argument("--force", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest: selftest()
    else: print(json.dumps(run(a.dir, time.time(), a.force), ensure_ascii=False))
