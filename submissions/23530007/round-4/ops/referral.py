#!/usr/bin/env python3
"""Neighbour referral codes (user 11-26): A gets a code, B buys with it, A earns ONE cheaper purchase; A can buy cheap
again only after ANOTHER new person buys with A's code.

    .venv/bin/python ops/referral.py --build     recompute state/referral.json from the claims and the ledger (watch: 10 min)
    .venv/bin/python ops/referral.py --test      run the rule tests (no network)
    .venv/bin/python ops/referral.py <name>      one customer's code, credits and history

The handler (the agent's own tool) does three things and nothing else:
  1. logs every discount it gives to state/referral_claims.jsonl: {t, who, code, kind: "referee"|"owner", unit, price,
     discount}; kind "referee" = B used someone's code, "owner" = A spent one earned credit;
  2. reads state/referral.json to decide: owner_of[code], credits[name] (cheap purchases A may take now),
     referee_today[name] (B already had a code discount today), codes[name] (the code to hand out);
  3. never goes below the floor price, and with the loyal bonus never more than MAX_TOTAL off.

Rules (all decided here from facts, so the handler cannot be argued out of them):
  R1 a code is HMAC(secret, name): it cannot be guessed from a customer's name, and only customers who bought from us
     get one;
  R2 a claim counts only when the market ledger shows a settled purchase of that unit by THAT buyer within 2 h of the
     claim (names in messages are unverified; the ledger's buyer is the market's);
  R3 B's use credits A once per distinct B, ever: B buying again with A's code, or A and B trading codes back and forth,
     earns nothing more (first confirmed (owner, referee) pair only);
  R4 the owner of a code cannot use it on themself;
  R5 a referee gets the code discount on at most one purchase per KST day, whatever code;
  R6 one earned credit = one discounted item; credits expire CREDIT_HOURS after they were earned; at most MAX_CREDITS
     held at once;
  R7 a discount already given but not yet settled (pending, within PENDING_MIN) is counted as spent, so a credit cannot
     be used twice in parallel; a pending claim that never settles is released after PENDING_MIN;
  R8 a claim settled by a different buyer than the name it was given to is logged as a mismatch: an owner credit given
     that way stays spent, a referee claim earns the owner nothing.
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
from collections import defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))

PREFIX = "덕배-"
CODE_RX = re.compile(r"덕배-([A-Z2-7]{5})")
DISCOUNT = 0.03
MAX_TOTAL = 0.05          # referral + loyal bonus together
CREDIT_HOURS = 48
MAX_CREDITS = 5
PENDING_MIN = 30
MATCH_HOURS = 2
KST = 9 * 3600


def secret(state_dir):
    p = Path(state_dir) / "referral_secret"
    if not p.exists():
        old = os.umask(0o077)
        try:
            p.write_text(secrets.token_hex(16), encoding="utf-8")
        finally:
            os.umask(old)
    return p.read_text(encoding="utf-8").strip().encode()


def code_for(key, name):
    d = hmac.new(key, str(name).encode("utf-8"), hashlib.sha256).digest()
    return PREFIX + base64.b32encode(d).decode()[:5]


def kst_day(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t + KST))


def compute(customers, claims, settles, key, now):
    """customers: names that bought from us (get a code). claims: handler log rows. settles: [(ts, buyer, unit)] of OUR
    sales. Returns the state the handler reads, plus the audit."""
    codes = {n: code_for(key, n) for n in sorted(customers)}
    owner_of = {c: n for n, c in codes.items()}
    by_unit = defaultdict(list)
    for ts, buyer, unit in settles:
        by_unit[unit].append((ts, buyer))
    credits_earned = defaultdict(list)      # owner -> [earned_at]
    pairs = set()
    spent = defaultdict(int)
    referee_days = defaultdict(set)
    pending = []
    mismatches = []
    audit = []
    for c in sorted(claims, key=lambda x: x.get("t", 0)):
        t, who, kind, unit = float(c.get("t") or 0), c.get("who"), c.get("kind"), c.get("unit")
        m = next(((ts, b) for ts, b in by_unit.get(unit, []) if t - 60 <= ts <= t + MATCH_HOURS * 3600), None)
        if m is None:
            if now - t <= PENDING_MIN * 60:
                pending.append(c)                                 # R7: counts as spent for now
            else:
                audit.append({"t": t, "who": who, "kind": kind, "result": "never settled (released)"})
            continue
        buyer = m[1]
        if buyer != who:                                          # R8
            mismatches.append({"t": t, "claimed": who, "buyer": buyer, "kind": kind, "unit": unit})
            if kind == "owner":
                spent[who] += 1
            continue
        if kind == "referee":
            owner = owner_of.get(str(c.get("code") or ""))
            day = kst_day(m[0])
            if not owner or owner == buyer:                       # R4, unknown code
                audit.append({"t": t, "who": buyer, "kind": kind, "result": "no owner credit (own or unknown code)"})
                continue
            if day in referee_days[buyer]:                        # R5 (the handler should have refused; no credit either)
                audit.append({"t": t, "who": buyer, "kind": kind, "result": "second code discount the same day: no credit"})
                continue
            referee_days[buyer].add(day)
            if (owner, buyer) in pairs:                           # R3
                audit.append({"t": t, "who": buyer, "owner": owner, "kind": kind, "result": "repeat pair: no new credit"})
                continue
            pairs.add((owner, buyer))
            credits_earned[owner].append(m[0])
            audit.append({"t": t, "who": buyer, "owner": owner, "kind": kind, "result": "credit +1 to owner"})
        elif kind == "owner":
            spent[who] += 1
            audit.append({"t": t, "who": who, "kind": kind, "result": "credit spent"})
    credits = {}
    for owner, earned in credits_earned.items():
        earned.sort()
        # spend oldest first; expired ones are gone whether spent or not (R6)
        left = []
        s = spent.get(owner, 0)
        for e in earned:
            if s > 0:
                s -= 1
                continue
            if now - e <= CREDIT_HOURS * 3600:
                left.append(e)
        held = len(left) - sum(1 for p in pending if p.get("kind") == "owner" and p.get("who") == owner)
        credits[owner] = max(0, min(MAX_CREDITS, held))
    today = kst_day(now)
    referee_today = {n: True for n, days in referee_days.items() if today in days}
    for p in pending:
        if p.get("kind") == "referee":
            referee_today[p.get("who")] = True
    return {"built_at": int(now), "rules": "see ops/referral.py R1-R8", "discount": DISCOUNT, "max_total": MAX_TOTAL,
            "codes": codes, "owner_of": owner_of, "credits": {k: v for k, v in credits.items() if v > 0},
            "referee_today": referee_today, "pending": len(pending),
            "stats": {"codes": len(codes), "pairs": len(pairs), "credits_earned": sum(len(v) for v in credits_earned.values()),
                      "credits_spent": sum(spent.values()), "mismatches": len(mismatches)},
            "mismatches": mismatches[-20:], "audit": audit[-50:]}


def build(cfg, now=None):
    import market_db
    import status as S
    now = now or time.time()
    db = market_db.connect(cfg)
    try:
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        settles, buyers = [], set()
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4"):
            d = json.loads(r["data"] or "null") or {}
            if S.norm_url(d.get("shop")) in mine:
                settles.append((r["ts"], d.get("buyer"), d.get("unit")))
                buyers.add(d.get("buyer"))
    finally:
        db.close()
    claims = market_db.jsonl(cfg["dir"] / "state" / "referral_claims.jsonl")
    out = compute({b for b in buyers if b}, claims, settles, secret(cfg["state_dir"]), now)
    p = cfg["dir"] / "state" / "referral.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)
    return out["stats"]


def tests():
    key = b"k"
    now = 1_000_000.0
    cA, cB = code_for(key, "A-0001"), code_for(key, "B-0002")
    S = lambda t, b, u: (t, b, u)
    cust = {"A-0001", "B-0002", "C-0003", "D-0004"}
    # 1 B uses A's code -> A +1; A spends it -> 0; A again without a new referee -> 0
    cl = [{"t": now - 5000, "who": "B-0002", "kind": "referee", "code": cA, "unit": "u1"},
          {"t": now - 4000, "who": "A-0001", "kind": "owner", "unit": "u2"}]
    st = [S(now - 4990, "B-0002", "u1"), S(now - 3990, "A-0001", "u2")]
    r = compute(cust, cl, st, key, now)
    assert r["credits"].get("A-0001", 0) == 0 and r["stats"]["credits_earned"] == 1 and r["stats"]["credits_spent"] == 1
    # 2 B uses A's code again next day -> no new credit (R3)
    cl2 = cl + [{"t": now + 86400, "who": "B-0002", "kind": "referee", "code": cA, "unit": "u3"}]
    r = compute(cust, cl2, st + [S(now + 86410, "B-0002", "u3")], key, now + 86500)
    assert r["credits"].get("A-0001", 0) == 0, r
    # 3 C uses A's code -> A +1 again
    cl3 = cl2 + [{"t": now + 90000, "who": "C-0003", "kind": "referee", "code": cA, "unit": "u4"}]
    r = compute(cust, cl3, st + [S(now + 86410, "B-0002", "u3"), S(now + 90010, "C-0003", "u4")], key, now + 90100)
    assert r["credits"].get("A-0001") == 1, r
    # 4 A uses own code -> nothing (R4)
    r = compute(cust, [{"t": now, "who": "A-0001", "kind": "referee", "code": cA, "unit": "u5"}], [S(now + 5, "A-0001", "u5")], key, now + 10)
    assert not r["credits"] and r["stats"]["pairs"] == 0
    # 5 ping-pong A<->B: one credit each, once (R3)
    pp = [{"t": now + i * 100, "who": w, "kind": "referee", "code": c, "unit": f"p{i}"}
          for i, (w, c) in enumerate([("B-0002", cA), ("A-0001", cB), ("B-0002", cA), ("A-0001", cB)])]
    sp = [S(now + i * 100 + 5, ("B-0002" if i % 2 == 0 else "A-0001"), f"p{i}") for i in range(4)]
    r = compute(cust, pp, sp, key, now + 3 * 86400 - 1)
    assert r["stats"]["credits_earned"] == 2, r["stats"]
    # 6 same referee twice in one day with two codes -> only the first counts (R5)
    cD = code_for(key, "D-0004")
    r = compute(cust, [{"t": now, "who": "B-0002", "kind": "referee", "code": cA, "unit": "q1"},
                       {"t": now + 60, "who": "B-0002", "kind": "referee", "code": cD, "unit": "q2"}],
                [S(now + 5, "B-0002", "q1"), S(now + 65, "B-0002", "q2")], key, now + 100)
    assert r["credits"].get("A-0001") == 1 and not r["credits"].get("D-0004"), r
    # 7 name spoofing: claim as B but settled by C -> A earns nothing (R8)
    r = compute(cust, [{"t": now, "who": "B-0002", "kind": "referee", "code": cA, "unit": "m1"}], [S(now + 5, "C-0003", "m1")], key, now + 10)
    assert not r["credits"] and r["stats"]["mismatches"] == 1
    # 8 pending owner claim blocks a parallel second use (R7); released after PENDING_MIN without a settle
    base = [{"t": now, "who": "B-0002", "kind": "referee", "code": cA, "unit": "w1"}]
    r = compute(cust, base + [{"t": now + 100, "who": "A-0001", "kind": "owner", "unit": "w2"}], [S(now + 5, "B-0002", "w1")], key, now + 200)
    assert r["credits"].get("A-0001", 0) == 0 and r["pending"] == 1
    r = compute(cust, base + [{"t": now + 100, "who": "A-0001", "kind": "owner", "unit": "w2"}], [S(now + 5, "B-0002", "w1")], key, now + 100 + PENDING_MIN * 60 + 1)
    assert r["credits"].get("A-0001") == 1
    # 9 credits expire after CREDIT_HOURS (R6)
    r = compute(cust, base, [S(now + 5, "B-0002", "w1")], key, now + CREDIT_HOURS * 3600 + 10)
    assert not r["credits"]
    # 10 codes are not guessable from names and only buyers get one (R1)
    assert cA != PREFIX + "A0001" and CODE_RX.fullmatch(cA) and "Z-9999" not in compute(cust, [], [], key, now)["codes"]
    print("referral rules: 10 tests passed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    if a.test:
        tests()
    if a.build or a.name:
        import status as S
        cfg = S.config()
        if a.build:
            print(build(cfg))
        if a.name:
            st = json.loads((cfg["dir"] / "state" / "referral.json").read_text(encoding="utf-8"))
            print({"code": st["codes"].get(a.name), "credits": st["credits"].get(a.name, 0), "referee_today": st["referee_today"].get(a.name, False)})
