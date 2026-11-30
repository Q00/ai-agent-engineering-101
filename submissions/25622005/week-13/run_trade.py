# One trade end to end: negotiation -> contract -> routing -> settlement -> event.
# Every step is appended as one line to logs/trade-3.jsonl; nothing in that file is ever rewritten.
#   python run_trade.py            (from this folder)
import hmac, json, os, sys, time
import contract as C
from mock_payment import Ledger, route_payment, settle_and_receipt, auth_tag, digest

HERE = os.path.dirname(os.path.abspath(__file__))
# Earlier logs are kept and not written to again: trade.jsonl (first attempt, its refund event has a wrong sign)
# and trade-2.jsonl (refund without a request step).
LOG = os.environ.get("TRADE_LOG") or os.path.join(HERE, "logs", "trade-3.jsonl")     # TRADE_LOG: replay into another file
MANDATE = os.environ.get("TRADE_MANDATE") or os.path.join(HERE, "mandate.json")
ACCOUNTS = ("user", "seller", "platform")
CONTRACT_ID = "soonyshop-o-ea3fa8af0ffb"       # the Round 4 order id of this deal


def read_log():
    if not os.path.exists(LOG):
        return []
    return [json.loads(l) for l in open(LOG, encoding="utf-8") if l.strip()]


def append(step: str, data: dict) -> dict:
    # Each record carries the hash of the one before it, so a removed or edited line breaks the chain.
    past = read_log()
    rec = {"seq": len(past) + 1, "step": step, "ts": time.time(),
           "prev": past[-1]["record_hash"] if past else None, "data": data}
    rec["record_hash"] = digest(rec)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"[{rec['seq']}] {step}")
    return rec


def ledger_from_log() -> Ledger:
    # The ledger lives in memory; rebuild it from the entries already in the log.
    ledger = Ledger()
    for rec in read_log():
        ledger.entries.extend(rec["data"].get("entries", []))
    return ledger


def main():
    if any(r["step"] == "event" and r["data"]["event"]["contract_id"] == CONTRACT_ID for r in read_log()):
        sys.exit(f"{CONTRACT_ID} is already settled in {LOG}; nothing appended")
    ledger = ledger_from_log()
    before = {a: ledger.balance(a) for a in ACCOUNTS}

    # 1. negotiation
    negotiation = json.load(open(os.path.join(HERE, "negotiation.json"), encoding="utf-8"))
    append("negotiation", negotiation)

    # 2. contract
    signed = C.seal(negotiation, CONTRACT_ID)
    problems = C.verify(signed)
    if problems:
        sys.exit(f"contract did not verify: {problems}")
    append("contract", signed)

    # 3. routing
    mandate = json.load(open(MANDATE, encoding="utf-8"))
    decision = route_payment(signed, mandate)
    routing = {"contract_id": CONTRACT_ID, "contract_hash": signed["hash"], "mandate": mandate,
               "amount": signed["body"]["offer"]["total"], "seller": signed["body"]["parties"]["seller"],
               "decision": decision, "human": None}
    if decision == "confirm":
        answer = input(f"pay {routing['amount']} to {routing['seller']}? [y/n] ").strip().lower()
        routing["human"] = {"answer": answer, "at": time.time()}
    append("routing", routing)
    if decision == "reject" or (decision == "confirm" and routing["human"]["answer"] != "y"):
        sys.exit("payment not executed")

    # 4. settlement
    n = len(ledger.entries)
    event = settle_and_receipt(ledger, signed)
    balances = {a: ledger.balance(a) for a in ACCOUNTS}
    total = sum(e["delta"] for e in ledger.entries)
    assert total == 0, "ledger out of balance"
    append("settlement", {"contract_id": CONTRACT_ID, "state": "settled", "entries": ledger.entries[n:],
                          "balances_before": before, "balances": balances, "sum_of_entries": total})

    # 5. event
    unsigned = {k: v for k, v in event.items() if k != "platform_auth_tag"}
    assert hmac.compare_digest(event["platform_auth_tag"], auth_tag(unsigned)), "platform tag does not verify"
    assert event["contract_id"] == CONTRACT_ID and event["contract_hash"] == signed["hash"]
    append("event", {"event": event, "platform_auth_tag_ok": True})
    print("balances", balances, "sum", total)


if __name__ == "__main__":
    main()
