"""Replay a transaction record and check it, using nothing but the record file and the public rules.

    python verify.py                         checks logs/trade-record.jsonl
    python verify.py FILE.jsonl              checks another record
    python verify.py --self-test             changes copies of the record in six ways and expects every one to be caught

This file imports nothing from the submission: the canonical form, the hashes, the HMAC tags, the routing rule, the 3% fee
and the state machine are written out again here, so the code that made the record is not trusted to check it.
What a third party needs besides the record: the three demo keys below (public on purpose) and this file.

Checked, per line and per contract:
  chain       every line names the hash of the line before it; the sequence has no gap
  order       negotiation -> contract -> routing -> (ledger, settled event) -> (ledger, refunded event); one contract line
  negotiation the transcript hash; the agreed price is the price on the seller's last checkout in the turns
  contract    schema, hash of the body, both party tags, total = unit price x qty = agreed price, contract id
  routing     the decision follows from the recorded mandate; nothing is paid without auto or a person's yes
  settlement  three entries (user -amount, seller +amount-fee, platform +fee), fee = round(3%), balances, sum 0
  event       schema, contract id and hash, amount, fee, the platform's tag
  refund      the opposite three entries under the same id, the settlement still in place, state refunded, accounts back
              where they were before the trade, sum 0, the refund event and its tag; no second refund
"""
import hashlib
import hmac
import json
import sys
import tempfile
from pathlib import Path

PLATFORM_SECRET = b"meshkit-demo-key"                       # mock_payment.py
PARTY_KEYS = {"user": b"week13-demo-user-key", "seller": b"week13-demo-seller-key"}    # contract.py
FEE_RATE = 0.03
ACCOUNTS = ("user", "seller", "platform")
ORDER = {None: ["negotiation"], "negotiation": ["contract"], "contract": ["routing"], "routing": ["ledger"],
         "ledger": ["event"], "event": ["ledger"]}


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()


def tag(key, x):
    return hmac.new(key, canonical(x), hashlib.sha256).hexdigest()


def route(contract, mandate):
    amount, seller = contract["body"]["offer"]["total"], contract["body"]["parties"]["seller"]
    if seller in mandate["blocked"]:
        return "reject"
    return "auto" if amount <= mandate["auto_limit"] and seller in mandate["trusted"] else "confirm"


def verify(path, out=print):
    lines = [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    bad = []

    def check(ok, what):
        if not ok:
            bad.append(what)
        out(("  ok    " if ok else "  FAIL  ") + what)

    out(f"record {Path(path).name}: {len(lines)} lines")
    prev = "0" * 64
    chain = True
    for i, x in enumerate(lines):
        chain = chain and x.get("seq") == i + 1 and x.get("prev") == prev
        prev = digest(x)
    check(chain, "chain: every line names the hash of the line before it, sequence 1.." + str(len(lines)))

    entries, per = [], {}                                   # the ledger replayed; per contract: what was seen
    balance = lambda acct: sum(e["delta"] for e in entries if e["acct"] == acct)
    for x in lines:
        cid, kind, d = x["contract_id"], x["kind"], x["data"]
        c = per.setdefault(cid, {"last": None, "state": None})
        tail = f"(line {x['seq']}, {cid})"
        check(kind in ORDER.get(c["last"], []), f"order: {kind} after {c['last']} {tail}")
        c["last"] = kind
        if kind == "negotiation":
            ag, sells = d["agreement"], [t for t in d["turns"] if t["role"] == "seller" and t.get("checkout")]
            check(d["transcript_sha256"] == hashlib.sha256(canonical(d["turns"])).hexdigest(), f"negotiation: transcript hash {tail}")
            check(ag.get("agreed") is True and bool(sells) and ag["price"] == sells[-1]["checkout"]["price"]
                  and ag["checkout"] == sells[-1]["checkout"], f"negotiation: agreed price {ag.get('price')} is the seller's last checkout {tail}")
            c["nego"], c["state"] = d, x["state"]
            check(x["state"] == "negotiated", f"state negotiated {tail}")
        elif kind == "contract":
            body, ag = d["body"], c["nego"]["agreement"]
            core = {"parties": body["parties"], "offer": body["offer"], "agreed_at": body["agreed_at"],
                    "transcript_sha256": body["negotiation"]["transcript_sha256"]}
            check(body["schema"] == "meshkit.transaction-contract/v1" and d["hash"] == digest(body), f"contract: schema and hash of the body {tail}")
            check(all(hmac.compare_digest(tag(PARTY_KEYS[p], body), d["auth_tags"][p]) for p in PARTY_KEYS), f"contract: user and seller tags {tail}")
            check(body["contract_id"] == cid == "ctr-" + digest(core)[:16], f"contract: id comes from the agreed terms {tail}")
            off = body["offer"]
            check(off["total"] == off["unit_price"] * off["qty"] == ag["price"] == body["evidence"]["seller_checkout"]["price"]
                  and body["parties"] == {"user": ag["user"], "seller": ag["seller"]}
                  and body["negotiation"]["transcript_sha256"] == c["nego"]["transcript_sha256"],
                  f"contract: total {off['total']} and parties are what the negotiation agreed {tail}")
            check("contract" not in c and x["state"] == "contracted", f"contract: sealed once, state contracted {tail}")
            c["contract"] = d
        elif kind == "routing":
            want = route(c["contract"], d["mandate"])
            human = d.get("human") or {}
            may_pay = want == "auto" or (want == "confirm" and human.get("present") and human.get("answer") in ("y", "yes"))
            check(d["decision"] == want, f"routing: {d['decision']} follows from the mandate (limit {d['mandate']['auto_limit']}) {tail}")
            check(d["executed"] == bool(may_pay) and x["state"] == ("routed" if may_pay else "rejected" if want == "reject" else "declined"),
                  f"routing: executed={d['executed']} only with auto or a person's yes {tail}")
            c["paid_ok"] = bool(may_pay)
        elif kind == "ledger" and "settled" not in c:
            amount = c["contract"]["body"]["offer"]["total"]
            fee = round(amount * FEE_RATE)
            want = {"user": -amount, "seller": amount - fee, "platform": fee}
            got = {e["acct"]: e["delta"] for e in d["entries"]}
            before = {a: balance(a) for a in ACCOUNTS}
            check(c.get("paid_ok") is True, f"settlement: only after a routing that may pay {tail}")
            check(len(d["entries"]) == 3 and got == want and all(e["txn"] == cid for e in d["entries"]),
                  f"settlement: entries {got} = -amount / +amount-fee / +fee, fee {fee} {tail}")
            entries.extend(d["entries"])
            after = {a: balance(a) for a in ACCOUNTS}
            check({a: d["balances_before"][a] for a in ACCOUNTS} == before and {a: d["balances_after"][a] for a in ACCOUNTS} == after
                  and sum(after.values()) == 0 == d["balances_after"]["sum"], f"settlement: balances {after}, sum 0 {tail}")
            c["settled"], c["before"], c["at"] = d, before, len(entries) - 3
            check(x["state"] == "settled", f"state settled {tail}")
        elif kind == "event" and d.get("event") == "settled":
            body = {k: v for k, v in d.items() if k != "platform_auth_tag"}
            amount = c["contract"]["body"]["offer"]["total"]
            check(d["schema"] == "meshkit.transaction-event/v1" and d["contract_id"] == cid and d["contract_hash"] == c["contract"]["hash"]
                  and d["amount"] == amount and d["fee"] == round(amount * FEE_RATE), f"event: settled, points at the contract id and hash {tail}")
            check(hmac.compare_digest(tag(PLATFORM_SECRET, body), d["platform_auth_tag"]) and "settled" in c, f"event: platform tag {tail}")
            c["settled_event"] = d
        elif kind == "ledger":                              # the refund's entries
            sett = {e["acct"]: e["delta"] for e in c["settled"]["entries"]}
            got = {e["acct"]: e["delta"] for e in d["entries"]}
            still = [e for e in entries if e["txn"] == cid]
            check("refund" not in c and "settled_event" in c, f"refund: of a settled contract, once {tail}")
            check(len(d["entries"]) == 3 and got == {a: -v for a, v in sett.items()} and all(e["txn"] == cid for e in d["entries"]),
                  f"refund: entries {got} are the settlement's with the signs turned, same id {tail}")
            check(len(still) == 3 and {e["acct"]: e["delta"] for e in still} == sett, f"refund: the settlement's entries are still in the ledger {tail}")
            others = {a: sum(e["delta"] for e in entries[c["at"]:] if e["txn"] != cid and e["acct"] == a) for a in ACCOUNTS}
            entries.extend(d["entries"])
            after = {a: balance(a) for a in ACCOUNTS}
            check(after["seller"] == c["before"]["seller"] + others["seller"] and after["user"] == c["before"]["user"] + others["user"],
                  f"refund: seller {after['seller']} and user {after['user']} are back where they were before the trade "
                  f"({c['before']['seller']}, {c['before']['user']}) {tail}")
            check(sum(after.values()) == 0 and {a: d["balances_after_refund"][a] for a in ACCOUNTS} == after
                  and not any(sum(e["delta"] for e in entries if e["txn"] == cid and e["acct"] == a) for a in ACCOUNTS),
                  f"refund: ledger sum 0, the contract's six entries cancel on every account {tail}")
            c["refund"] = d
            check(x["state"] == "refunded", f"state refunded {tail}")
        elif kind == "event":
            body = {k: v for k, v in d.items() if k != "platform_auth_tag"}
            check(d.get("event") == "refunded" and d["schema"] == "meshkit.transaction-event/v1" and d["contract_id"] == cid
                  and d["contract_hash"] == c["contract"]["hash"] and d["refunds"] == c["settled_event"]["platform_auth_tag"]
                  and d["amount"] == c["settled_event"]["amount"] and "refund" in c, f"event: refunded, points at the contract and the settlement it undoes {tail}")
            check(hmac.compare_digest(tag(PLATFORM_SECRET, body), d["platform_auth_tag"]), f"event: platform tag {tail}")
        c["state"] = x["state"]
    total = {a: balance(a) for a in ACCOUNTS}
    check(sum(total.values()) == 0, f"ledger: {len(entries)} entries, balances {total}, sum {sum(total.values())}")
    for cid, c in per.items():
        out(f"  {cid}: {c['state']}")
    out(f"RESULT {'OK' if not bad else 'FAILED'}: {len(bad)} problem(s)")
    return bad


def self_test(path):
    """Six ways to change a record after the fact. Each copy must fail the checks."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    objs = [json.loads(x) for x in lines]
    first = {k: next((i for i, o in enumerate(objs) if o["kind"] == k), None) for k in ("contract", "ledger", "event", "routing")}

    def edit(i, fn):
        o = json.loads(lines[i]); fn(o)
        return lines[:i] + [json.dumps(o, ensure_ascii=False, sort_keys=True)] + lines[i + 1:]
    cases = {
        "ledger entry changed (seller +1)": edit(first["ledger"], lambda o: o["data"]["entries"][1].__setitem__("delta", o["data"]["entries"][1]["delta"] + 1)),
        "contract total changed": edit(first["contract"], lambda o: o["data"]["body"]["offer"].__setitem__("total", 1)),
        "event amount changed": edit(first["event"], lambda o: o["data"].__setitem__("amount", 1)),
        "routing decision changed": edit(first["routing"], lambda o: o["data"].__setitem__("decision", "confirm")),
        "a line removed": lines[:first["ledger"]] + lines[first["ledger"] + 1:],
        "two lines swapped": lines[:first["contract"]] + [lines[first["routing"]], lines[first["contract"]]] + lines[first["routing"] + 1:],
    }
    missed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, body in cases.items():
            p = Path(tmp) / "tampered.jsonl"
            p.write_text("\n".join(body) + "\n", encoding="utf-8")
            try:
                problems = verify(p, out=lambda *_: None)
            except Exception as e:                           # a broken record may not even replay: that is a catch too
                problems = [f"{type(e).__name__}: {e}"]
            print(f"  {'caught' if problems else 'MISSED'}  {name}: {len(problems)} problem(s), first: {problems[0] if problems else '-'}")
            missed += not problems
    print(f"SELF-TEST {'OK' if not missed else 'FAILED'}: {len(cases) - missed} of {len(cases)} changes caught")
    return missed


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    target = args[0] if args else str(Path(__file__).resolve().parent / "logs" / "trade-record.jsonl")
    sys.exit(1 if (self_test(target) if "--self-test" in sys.argv else verify(target)) else 0)
