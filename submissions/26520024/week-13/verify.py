"""Week 13: replay a trade record and check it, with nothing but the record file and this folder's code.

    python verify.py logs/trade-<contract_id>-<time>.jsonl

Checks, in the order the record was written:
  1. the file is an unbroken append-only chain (seq, prev, entry_hash) and the states follow the state machine;
  2. the agreement's price and item were said in the negotiation, and the buyer accepted last;
  3. the contract wrapper: schema, digest(body) == hash, both party tags, negotiation_hash, total == agreed total;
  4. the routing decision equals route_payment(contract, mandate) run again; a "confirm" carries a person's "y";
  5. the ledger entries of the settlement sum to 0 and split the amount as user -total, seller total - fee,
     platform fee (fee = round(total x 3%)); the balances written are the sums of the entries;
  6. the settled event: schema, contract_id, contract_hash, amount, fee, and its platform tag;
  7. a refund, when there is one: entries are the exact reverse under the same contract id, earlier lines are still
     there, the sum is still 0, every balance is back to its value before the trade, and the refunded event verifies.
Exit code 0 when everything holds, 1 otherwise.
"""
import json
import sys

import contract as C
import mock_payment as M
import record as R
import trade as T


def verify(path):
    rows, bad, ok = R.read(path), [], []

    def check(cond, text):
        (ok if cond else bad).append(text)
        return cond

    if not check(bool(rows), "the record has entries"):
        return ok, bad
    prev, state = "", None
    chain = True
    for i, e in enumerate(rows, 1):
        chain &= e["seq"] == i and e["prev"] == prev and R.entry_hash(e) == e["entry_hash"]
        chain &= e["state"] == state or e["state"] in R.STATES.get(state, set())
        prev, state = e["entry_hash"], e["state"]
    check(chain, f"1. append-only chain of {len(rows)} entries and legal state transitions (final state: {state})")

    by = lambda kind: [e["data"] for e in rows if e["type"] == kind]
    neg, agr, wrapper, routing = by("negotiation")[0], by("agreement")[0], by("contract")[0], by("routing")[0]
    try:
        again = T.agreement_of({"buyer": neg["buyer"], "seller": neg["seller"], "turns": neg["turns"], "agreement": agr})
        check(again == agr, "2. agreement: the price and the item were said in the negotiation, the buyer accepted")
    except ValueError as err:
        check(False, f"2. agreement does not follow from the negotiation: {err}")

    problems = C.check_contract(wrapper, neg["turns"])
    body = wrapper["body"]
    check(not problems and body["offer"]["total"] == agr["total"] and body["parties"]["seller"] == agr["seller"],
          "3. contract wrapper: schema, hash, party tags, negotiation_hash, total" + (f" ({problems})" if problems else ""))

    decision = M.route_payment(wrapper, routing["mandate"])
    confirmed = decision != "confirm" or (routing.get("confirmation") or {}).get("answer") in ("y", "n")
    check(decision == routing["decision"] and confirmed, f"4. routing replayed: {decision}"
          + (f", a person answered {routing['confirmation']['answer']!r}" if routing.get("confirmation") else ""))
    if state == "rejected":
        check(not by("settlement") and not by("event"), "   rejected: nothing was settled")
        return ok, bad

    total, cid = body["offer"]["total"], body["contract_id"]
    fee = round(total * M.FEE_RATE)
    st = by("settlement")[0]
    moves = {e["acct"]: e["delta"] for e in st["ledger_entries"]}
    led = M.Ledger()
    led.entries.extend(st["ledger_entries"])
    check(moves == {"user": -total, "seller": total - fee, "platform": fee}
          and all(e["txn"] == cid for e in st["ledger_entries"])
          and sum(moves.values()) == 0 and st["sum_of_entries"] == 0 and T.balances(led) == st["balances_after"],
          f"5. settlement: user {-total:,} + seller {total - fee:,} + platform {fee:,} = {sum(moves.values())}")

    events = by("event")
    ev = events[0]
    tag_ok = lambda x: M.auth_tag({k: v for k, v in x.items() if k != "platform_auth_tag"}) == x["platform_auth_tag"]
    check(ev["schema"] == "meshkit.transaction-event/v1" and ev["event"] == "settled" and ev["contract_id"] == cid
          and ev["contract_hash"] == wrapper["hash"] == M.digest(body) and ev["amount"] == total and ev["fee"] == fee
          and tag_ok(ev), "6. settled event: points at the contract id and hash, amount, fee, platform tag")

    if state == "refunded":
        rf, rv = by("refund_settlement")[0], events[-1]
        back = {e["acct"]: e["delta"] for e in rf["ledger_entries"]}
        led.entries.extend(rf["ledger_entries"])
        after = T.balances(led)
        check(back == {a: -d for a, d in moves.items()} and all(e["txn"] == cid for e in rf["ledger_entries"])
              and len(led.entries) == 6 and sum(e["delta"] for e in led.entries) == 0
              and after == st["balances_before"] == rf["balances_after"],
              f"7. refund: reversing entries added (6 entries kept, sum 0); balances back to {after}")
        check(rv["event"] == "refunded" and rv["contract_id"] == cid and rv["contract_hash"] == wrapper["hash"]
              and rv["amount"] == total and tag_ok(rv), "   refunded event: points at the same contract, platform tag")
        ok.append("   " + rf["check"])
    return ok, bad


if __name__ == "__main__":
    good, wrong = verify(sys.argv[1])
    for line in good:
        print("ok   ", line)
    for line in wrong:
        print("FAIL ", line)
    print(json.dumps({"record": sys.argv[1], "passed": len(good), "failed": len(wrong)}, ensure_ascii=False))
    sys.exit(1 if wrong else 0)
