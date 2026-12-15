"""Independently replay a completed Week 13 settlement and refund JSONL journal."""
import argparse
import hmac
import json
from pathlib import Path
import re

from protocol import ACCOUNTS, CONTRACT_SCHEMA, EVENT_SCHEMA, canonical, digest, tag


def require(condition, error):
    if not condition:
        raise ValueError(error)


def same(actual, expected, label):
    require(canonical(actual) == canonical(expected), f"{label} mismatch")


def read_chain(path):
    rows, prior = [], None
    with Path(path).open(encoding="utf-8") as file:
        for seq, line in enumerate(file, 1):
            row = json.loads(line)
            supplied = row.pop("sha256")
            require(set(row) == {"seq", "previous", "kind", "data"}, f"row {seq}: invalid fields")
            same(row["seq"], seq, f"row {seq}: sequence")
            same(row["previous"], prior, f"row {seq}: previous hash")
            require(hmac.compare_digest(supplied, digest(row)), f"row {seq}: digest mismatch")
            rows.append((row["kind"], row["data"]))
            prior = supplied
    return rows


def verify_agreement(agreement, wrapper):
    body = wrapper["body"]
    require(set(wrapper) == {"body", "hash", "auth_tags"}
            and set(body) == {"schema", "contract_id", "parties", "offer"},
            "contract wrapper fields")
    require(body["schema"] == CONTRACT_SCHEMA, "contract schema")
    require(re.fullmatch(r"w13-[a-f0-9]{32}", body["contract_id"]) is not None, "contract ID")
    require(hmac.compare_digest(wrapper["hash"], digest(body)), "contract body hash")
    expected_tags = {role: tag(role, body) for role in ("user", "seller")}
    same(wrapper["auth_tags"], expected_tags, "contract HMAC tags")

    buyer, seller, offer = agreement["buyer"], agreement["seller"], agreement["offer"]
    require(all(isinstance(name, str) and name for name in (buyer, seller)), "empty participant")
    same(body["parties"], {"user": buyer, "seller": seller}, "contract parties")
    same(body["offer"], offer, "contract offer")
    require(set(offer) == {"offer_id", "sku", "grade", "quantity", "total", "currency"},
            "offer fields")
    require(re.fullmatch(r"offer-[a-f0-9]{32}", offer["offer_id"]) is not None, "offer ID")
    require(all(isinstance(offer[key], str) and offer[key] for key in ("sku", "grade")), "offer item")
    require(type(offer["quantity"]) is int and offer["quantity"] > 0
            and type(offer["total"]) is int and offer["total"] > 0
            and offer["currency"] == "credits", "offer amount or currency")

    request = agreement["request"].split()
    require(len(request) == 3 and request[:2] == ["quote", offer["sku"]]
            and request[2].isascii() and request[2].isdecimal()
            and int(request[2]) >= offer["total"], "request or budget")
    same(agreement["acceptance"].split(), ["accept", offer["offer_id"]], "buyer acceptance")
    same(agreement["summary"], f"{buyer} agreed to buy {offer['sku']} grade {offer['grade']} "
                               f"from {seller} for {offer['total']} credits.", "agreement text")
    return body


def verify_event(event, state, wrapper, amount, fee):
    payload = dict(event)
    supplied = payload.pop("platform_auth_tag")
    timestamp_key = {"settled": "settled_at", "refunded": "refunded_at"}[state]
    timestamp = payload[timestamp_key]
    require(type(timestamp) is int and timestamp > 0, f"{state} event timestamp")
    same(payload, {"schema": EVENT_SCHEMA, "event": state, "contract_id": wrapper["body"]["contract_id"],
                   "contract_hash": wrapper["hash"], "amount": amount, "fee": fee,
                   timestamp_key: timestamp}, f"{state} event")
    require(hmac.compare_digest(supplied, tag("platform", payload)), f"{state} event HMAC")
    return timestamp


def replay_ledger(rows, txn, deltas, phase, starting):
    same(rows, [{"txn": txn, "acct": account, "delta": deltas[account], "phase": phase}
                for account in ACCOUNTS], f"{phase} entries")
    result = dict(starting)
    for row in rows:
        result[row["acct"]] += row["delta"]
    require(sum(result.values()) == 0, f"{phase} ledger is unbalanced")
    return result


def replay(path):
    rows = read_chain(path)
    kinds = [kind for kind, _ in rows]
    expected = ["agreement", "contract", "routing", "settlement_ledger", "settled",
                "refund_ledger", "refunded", "refund_check"]
    if kinds[3:4] == ["confirmation"]:
        expected.insert(3, "confirmation")
    same(kinds, expected, "record order or completeness")
    data = dict(rows)
    wrapper = data["contract"]
    body = verify_agreement(data["agreement"], wrapper)
    amount, seller = body["offer"]["total"], body["parties"]["seller"]
    routing = data["routing"]
    mandate = routing["mandate"]
    require(set(routing) == {"decision", "mandate"}
            and set(mandate) == {"auto_limit", "trusted", "blocked"}, "mandate fields")
    require(type(mandate["auto_limit"]) is int and mandate["auto_limit"] >= 0, "mandate limit")
    for key in ("trusted", "blocked"):
        require(isinstance(mandate[key], list)
                and all(isinstance(item, str) and item for item in mandate[key]), f"mandate {key}")
    require(seller not in mandate["blocked"], "blocked seller was paid")
    automatic = seller in mandate["trusted"] and amount <= mandate["auto_limit"]
    same(routing["decision"], "auto" if automatic else "confirm", "payment route")
    if automatic:
        require("confirmation" not in data, "unexpected confirmation")
    else:
        same(data.get("confirmation"), {"actor": body["parties"]["user"], "approved": True},
             "required user confirmation")

    # Integer nearest rounding with ties to even, independent of the payment implementation.
    fee, rest = divmod(amount * 3, 100)
    if rest > 50 or (rest == 50 and fee % 2):
        fee += 1
    deltas = {"user": -amount, "seller": amount - fee, "platform": fee}
    txn = body["contract_id"]
    opening = dict.fromkeys(ACCOUNTS, 0)
    ledger = data["settlement_ledger"]
    settled = replay_ledger(ledger["entries"], txn, deltas, "settlement", opening)
    same(ledger["balances"], settled, "settlement balances")
    same(ledger["sum"], 0, "settlement total")
    settled_at = verify_event(data["settled"], "settled", wrapper, amount, fee)

    refund = data["refund_ledger"]
    reversed_deltas = {acct: -delta for acct, delta in deltas.items()}
    after = replay_ledger(refund["appended"], txn, reversed_deltas, "refund", settled)
    same(refund["balances"], after, "refund balances")
    same(refund["sum"], 0, "refund total")
    same(after, opening, "restored balances")
    require(verify_event(data["refunded"], "refunded", wrapper, amount, fee) >= settled_at,
            "refund predates settlement")
    same(data["refund_check"], {"before": opening, "after": after, "state": "refunded",
                               "line": "user 0 == 0; seller 0 == 0"}, "refund check")
    return {"contract_id": txn, "route": routing["decision"], "settled": settled,
            "refunded": after, "refund_check": data["refund_check"]["line"],
            "rows": len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    args = parser.parse_args()
    try:
        report = replay(args.journal)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"FAIL: {error}\n")
    print("PASS: " + json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
