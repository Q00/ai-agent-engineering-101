"""Third-party replay of logs/trade-record.jsonl. Reads the record and mock_payment.py only (never trade.py), rebuilds
the ledger from the ledger lines, and checks what the assignment asks:

    python verify.py [--record logs/trade-record.jsonl] [--head <hash of the last line>] [--mandate mandate.json]

Exit 0 when every check passes. --head catches a record cut short; --mandate re-decides every routing line.
"""
import argparse, hashlib, hmac, json, sys
from pathlib import Path
import mock_payment as mp

PARTY_KEYS = {"seller": b"week13-demo-seller-key", "buyer": b"week13-demo-buyer-key"}
STATES = {None: {"created"}, "created": {"paid", "rejected", "canceled"}, "paid": {"settled"}, "settled": {"refunded"}}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--record", default="logs/trade-record.jsonl")
    ap.add_argument("--head"); ap.add_argument("--mandate", default="mandate.json"); a = ap.parse_args(argv)
    lines = [json.loads(l) for l in Path(a.record).read_text(encoding="utf-8").splitlines() if l.strip()]
    mandate = json.loads(Path(a.mandate).read_text(encoding="utf-8")) if Path(a.mandate).exists() else None
    fails, prev = [], "0" * 64
    # 1. the chain: each line hashes to its own hash and points at the previous one; nothing inserted, removed or edited
    for i, l in enumerate(lines, 1):
        body = {k: v for k, v in l.items() if k != "hash"}
        if l["seq"] != i or l["prev"] != prev or mp.digest(body) != l["hash"]:
            fails.append(f"line {i}: chain broken")
        prev = l["hash"]
    if a.head and prev != a.head:
        fails.append(f"head {prev[:12]} != expected {a.head[:12]} (record cut or changed)")
    # 2. contracts: sealed body hashes and party tags; the negotiation they cite is in the record
    contracts, negs = {}, {l["data"]["hash"] for l in lines if l["kind"] == "negotiation"}
    for l in (x for x in lines if x["kind"] == "contract"):
        w, cid = l["data"], l["data"]["body"]["contract_id"]; contracts[cid] = w
        if mp.digest(w["body"]) != w["hash"]:
            fails.append(f"{cid}: contract hash mismatch")
        for p, k in PARTY_KEYS.items():
            if not hmac.compare_digest(w["auth_tags"].get(p, ""), hmac.new(k, w["hash"].encode(), hashlib.sha256).hexdigest()):
                fails.append(f"{cid}: {p} tag invalid")
        if w["body"]["negotiation_hash"] not in negs:
            fails.append(f"{cid}: negotiation not in the record")
        if w["body"]["offer"]["total"] != w["body"]["offer"]["unit_price"] * w["body"]["offer"]["qty"]:
            fails.append(f"{cid}: total != unit_price x qty")
    # 3. routing re-decided from the mandate file; 4. states move only along the allowed arrows
    state = {}
    for l in lines:
        d = l["data"]
        if l["kind"] == "routing" and mandate and d["contract_id"] in contracts:
            if mp.route_payment(contracts[d["contract_id"]], mandate) != d["decision"]:
                fails.append(f"{d['contract_id']}: routing {d['decision']} does not follow mandate.json")
        if l["kind"] == "state":
            if d["from"] != state.get(d["contract_id"]) or d["to"] not in STATES.get(d["from"], set()):
                fails.append(f"{d['contract_id']}: illegal state {d['from']} -> {d['to']}")
            state[d["contract_id"]] = d["to"]
    # 5. ledger: every line sums to 0, the replayed balances equal the recorded ones, settled amounts match the contract
    led = mp.Ledger(); settled_moves = {}
    for l in (x for x in lines if x["kind"] == "ledger"):
        d = l["data"]
        if sum(d["moves"].values()) != 0:
            fails.append(f"{d['txn']}: ledger line sums to {sum(d['moves'].values())}"); continue   # the Ledger would refuse it
        led.post(d["txn"], d["moves"])
        if {k: led.balance(k) for k in d["balances"]} != d["balances"]:
            fails.append(f"{d['txn']}: recorded balances differ from the replay")
        if d.get("reverses"):
            if {k: -v for k, v in d["moves"].items()} != settled_moves.get(d["txn"]):
                fails.append(f"{d['txn']}: refund entries are not the exact opposite of the settlement")
        else:
            settled_moves[d["txn"]] = d["moves"]
            w = contracts.get(d["txn"])
            if w:
                amt = w["body"]["offer"]["total"]; fee = round(amt * mp.FEE_RATE)
                if d["moves"] != {"user": -amt, "seller": amt - fee, "platform": fee}:
                    fails.append(f"{d['txn']}: settlement moves do not match the contract total and fee")
    if sum(e["delta"] for e in led.entries) != 0:
        fails.append("all entries do not sum to 0")
    # 6. events carry the contract id and hash and a valid platform tag; a refund has its reverse ledger line and state
    for l in (x for x in lines if x["kind"] == "event"):
        e = dict(l["data"]); tag = e.pop("platform_auth_tag", "")
        if not hmac.compare_digest(tag, mp.auth_tag(e)):
            fails.append(f"{e['contract_id']}: platform tag invalid on {e['event']}")
        w = contracts.get(e["contract_id"])
        if not w or w["hash"] != e["contract_hash"]:
            fails.append(f"{e['contract_id']}: event cites an unknown contract or hash")
        if e["event"] == "refunded" and state.get(e["contract_id"]) != "refunded":
            fails.append(f"{e['contract_id']}: refund event without the refunded state")
    for cid, st in state.items():
        if st == "refunded":
            cnt = sum(1 for x in lines if x["kind"] == "ledger" and x["data"]["txn"] == cid)
            if cnt != 2:
                fails.append(f"{cid}: refunded but {cnt} ledger lines (need settle + reverse)")
    bal = {k: led.balance(k) for k in ("user", "seller", "platform")}
    print(f"{len(lines)} lines, {len(contracts)} contracts, states {dict(state)}, balances {bal}, head {prev[:16]}…")
    for f in fails:
        print("FAIL", f)
    print("OK: every check passed" if not fails else f"{len(fails)} check(s) failed")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
