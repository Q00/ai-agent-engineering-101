# Refunds a settled trade by appending the opposite ledger entries under the same txn id.
# The original payment stays in the log; the state moves settled -> refunded.
#   python refund.py [contract_id] [reason]
import sys, time
from mock_payment import auth_tag
from run_trade import ACCOUNTS, CONTRACT_ID, append, ledger_from_log, read_log


def state_of(contract_id: str, log: list):
    # The state is not stored anywhere: it is the last state the log recorded for this contract.
    state = None
    for rec in log:
        if rec["step"] in ("settlement", "refund") and rec["data"]["contract_id"] == contract_id:
            state = rec["data"]["state"]
    return state


def refund(contract_id: str, reason: str):
    log = read_log()
    state = state_of(contract_id, log)
    if state != "settled":
        sys.exit(f"{contract_id} is {state}, not settled; nothing appended")
    settlement = next(r for r in log if r["step"] == "settlement" and r["data"]["contract_id"] == contract_id)
    contract = next(r for r in log if r["step"] == "contract" and r["data"]["body"]["contract_id"] == contract_id)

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
    append("refund", {"contract_id": contract_id, "state": "refunded", "from_state": state, "reason": reason,
                      "refunds_record_seq": settlement["seq"], "entries": ledger.entries[n:],
                      "balances": balances, "sum_of_entries": total, "check": check})

    event = {"schema": "meshkit.transaction-event/v1", "event": "refunded", "contract_id": contract_id,
             "contract_hash": contract["data"]["hash"], "amount": moves["user"], "fee": -moves["platform"],   # moves are the refund: user +amount, platform -fee
             "refunded_at": time.time()}
    event["platform_auth_tag"] = auth_tag(event)
    append("event", {"event": event, "platform_auth_tag_ok": True})
    print("balances", balances, "sum", total)
    print(check)


if __name__ == "__main__":
    refund(sys.argv[1] if len(sys.argv) > 1 else CONTRACT_ID,
           sys.argv[2] if len(sys.argv) > 2 else "refund case for the week-13 assignment")
