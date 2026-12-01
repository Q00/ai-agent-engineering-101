# Refund in two appended steps; the original payment stays in the log.
#   python refund.py request [reason]    settled          -> refund_requested   (the user asks, citing the receipt)
#   python refund.py execute             refund_requested -> refunded           (opposite entries + a refund receipt)
import sys, time
from mock_payment import auth_tag
from run_trade import ACCOUNTS, CONTRACT_ID, append, ledger_from_log, read_log

STATE_STEPS = ("settlement", "refund_request", "refund")


def state_of(contract_id: str, log: list):
    # The state is not stored anywhere: it is the last state the log recorded for this contract.
    state = None
    for rec in log:
        if rec["step"] in STATE_STEPS and rec["data"]["contract_id"] == contract_id:
            state = rec["data"]["state"]
    return state


def find(log, step, contract_id, event=None):
    for rec in log:
        d = rec["data"]
        if rec["step"] != step:
            continue
        if step == "event" and d["event"]["contract_id"] == contract_id and d["event"]["event"] == event:
            return rec
        if step == "contract" and d["body"]["contract_id"] == contract_id:
            return rec
        if step not in ("event", "contract") and d.get("contract_id") == contract_id:
            return rec
    sys.exit(f"no {step} record for {contract_id}")


def request(contract_id: str, reason: str):
    log = read_log()
    state = state_of(contract_id, log)
    if state != "settled":
        sys.exit(f"{contract_id} is {state}, not settled; nothing appended")
    contract = find(log, "contract", contract_id)
    receipt = find(log, "event", contract_id, "settled")
    # The request names the receipt it wants undone, so it cannot be moved to another payment.
    append("refund_request", {
        "contract_id": contract_id, "state": "refund_requested", "from_state": state,
        "requested_by": contract["data"]["body"]["parties"]["user"], "reason": reason, "requested_at": time.time(),
        "receipt_record_seq": receipt["seq"], "receipt_auth_tag": receipt["data"]["event"]["platform_auth_tag"],
        "amount": receipt["data"]["event"]["amount"]})


def execute(contract_id: str):
    log = read_log()
    state = state_of(contract_id, log)
    if state != "refund_requested":
        sys.exit(f"{contract_id} is {state}, not refund_requested; nothing appended")
    settlement = find(log, "settlement", contract_id)
    contract = find(log, "contract", contract_id)
    asked = find(log, "refund_request", contract_id)

    # The opposite of what the settlement posted, account by account.
    moves = {e["acct"]: -e["delta"] for e in settlement["data"]["entries"]}
    ledger = ledger_from_log()
    n = len(ledger.entries)
    ledger.post(contract_id, moves)              # raises if the moves do not sum to 0

    balances = {a: ledger.balance(a) for a in ACCOUNTS}
    total = sum(e["delta"] for e in ledger.entries)
    before = settlement["data"]["balances_before"]
    restored = balances["seller"] == before["seller"] and balances["user"] == before["user"]
    check = (f"check: seller {balances['seller']} == {before['seller']} before the trade, "
             f"user {balances['user']} == {before['user']} before the trade -> {'OK' if restored else 'MISMATCH'}")
    assert total == 0 and restored, check
    append("refund", {"contract_id": contract_id, "state": "refunded", "from_state": state,
                      "refunds_record_seq": settlement["seq"], "request_record_seq": asked["seq"],
                      "entries": ledger.entries[n:], "balances": balances, "sum_of_entries": total, "check": check})

    # The refund receipt: a second event for the same contract. The first receipt is not withdrawn or edited.
    event = {"schema": "meshkit.transaction-event/v1", "event": "refunded", "contract_id": contract_id,
             "contract_hash": contract["data"]["hash"], "amount": moves["user"], "fee": -moves["platform"],
             "refunds_receipt_auth_tag": asked["data"]["receipt_auth_tag"], "refunded_at": time.time()}
    event["platform_auth_tag"] = auth_tag(event)
    append("event", {"event": event, "platform_auth_tag_ok": True})
    print("balances", balances, "sum", total)
    print(check)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "request":
        request(CONTRACT_ID, sys.argv[2] if len(sys.argv) > 2 else "refund requested by the user")
    elif cmd == "execute":
        execute(CONTRACT_ID)
    else:
        sys.exit("usage: python refund.py request [reason] | python refund.py execute")
