"""Week 13: one deal closed end to end on the lecture's mock payment layer, then refunded.

Steps, each appended to logs/transactions.jsonl (one run = one run id, nothing is ever rewritten):
  1 agreement   the negotiation (a fixed script: buyer offer, seller counter, buyer accepts)
  2 contract    meshkit.transaction-contract/v1 wrapper {body, hash, auth_tags}
  3 routing     route_payment(contract, mandate) -> auto / confirm / reject
  4 settlement  settle_and_receipt(): ledger entries of user, seller, platform and their sum (must be 0)
  5 event       the meshkit.transaction-event/v1 settled event and its platform tag check
  6 refund      reverse entries appended under the same txn id, state settled -> refunded, sum still 0,
                and the one-line check that seller and user balances are back to their values before the deal

Run:  python deal.py          then  python verify.py  (re-checks everything from the log alone)
"""
import hmac, hashlib, json, time, uuid
from pathlib import Path

import mock_payment as mp

HERE = Path(__file__).resolve().parent
LOG = HERE / "logs" / "transactions.jsonl"
MANDATE = json.loads((HERE / "mandate.json").read_text(encoding="utf-8"))
# Demo keys for the two parties' contract tags (HMAC like the platform tag, not public-key signatures).
PARTY_KEYS = {"buyer": b"week13-demo-buyer-key", "seller": b"week13-demo-seller-key"}
SELLER = "Kiro Select 가구·가전"
ITEM = {"sku": "G0667d440", "name": "지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸", "grade": "A", "list_price": 347850}
RUN = uuid.uuid4().hex[:8]


def append(step, **data):
    row = {"run": RUN, "step": step, "at": round(time.time(), 3), **data}
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:          # append only
        f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    print(f"[{step}] {json.dumps(data, ensure_ascii=False)[:200]}")


def negotiate():
    turns = [{"from": "buyer", "say": "퀸 매트리스 A등급, 320,000원에 살 수 있을까요?", "offer": 320000},
             {"from": "seller", "say": "지금 347,850원입니다. 335,000원까지 맞춰 드릴게요.", "offer": 335000},
             {"from": "buyer", "say": "335,000원에 살게요.", "accept": 335000}]
    return {"buyer": "demo-buyer-01", "seller": SELLER, "item": ITEM, "qty": 1, "price": turns[-1]["accept"],
            "warranty_hours": 72, "turns": turns}


def make_contract(agreement):
    body = {"schema": "meshkit.transaction-contract/v1",
            "contract_id": "c-" + mp.digest(agreement)[:12],
            "parties": {"buyer": agreement["buyer"], "seller": agreement["seller"]},
            "item": agreement["item"],
            "offer": {"unit_price": agreement["price"], "qty": agreement["qty"],
                      "total": agreement["price"] * agreement["qty"], "currency": "KRW"},
            "terms": {"warranty_hours": agreement["warranty_hours"]},
            "agreement_hash": mp.digest(agreement)}
    tags = {p: hmac.new(k, mp.canonical(body), hashlib.sha256).hexdigest() for p, k in PARTY_KEYS.items()}
    return {"body": body, "hash": mp.digest(body), "auth_tags": tags}


def balances(ledger):
    b = {a: ledger.balance(a) for a in ("user", "seller", "platform")}
    return dict(b, sum=sum(b.values()))


def refund(ledger, contract, settled):
    # The reverse of the settlement, appended under the same txn id. Nothing is removed.
    amount, fee, txn = settled["amount"], settled["fee"], settled["contract_id"]
    ledger.post(txn, {"user": amount, "seller": -(amount - fee), "platform": -fee})
    event = {"schema": "meshkit.transaction-event/v1", "event": "refunded", "contract_id": txn,
             "contract_hash": contract["hash"], "refunds_event": mp.digest(settled),
             "amount": amount, "fee": fee, "refunded_at": time.time()}
    event["platform_auth_tag"] = mp.auth_tag(event)
    return event


def main():
    ledger = mp.Ledger()
    before = balances(ledger)
    agreement = negotiate()
    append("1_agreement", agreement=agreement)

    contract = make_contract(agreement)
    append("2_contract", contract=contract, state="contracted")

    decision = mp.route_payment(contract, MANDATE)
    over = json.loads(json.dumps(contract)); over["body"]["offer"]["total"] = MANDATE["auto_limit"] + 1
    append("3_routing", mandate=MANDATE, decision=decision,
           probe_over_limit={"total": over["body"]["offer"]["total"], "decision": mp.route_payment(over, MANDATE)})
    if decision == "reject":
        append("stop", reason="rejected by the mandate"); return
    if decision == "confirm" and input(f"Pay {contract['body']['offer']['total']:,}? [y/N] ").strip().lower() != "y":
        append("stop", reason="the person did not confirm"); return

    settled = mp.settle_and_receipt(ledger, contract)
    after = balances(ledger)
    assert after["sum"] == 0
    append("4_settlement", balances_before=before, entries=ledger.entries, balances=after, state="settled")

    tag_ok = hmac.compare_digest(settled["platform_auth_tag"],
                                 mp.auth_tag({k: v for k, v in settled.items() if k != "platform_auth_tag"}))
    append("5_event", event=settled, platform_tag_ok=tag_ok,
           refers_to_contract=settled["contract_id"] == contract["body"]["contract_id"] and settled["contract_hash"] == contract["hash"])

    refunded = refund(ledger, contract, settled)
    final = balances(ledger)
    check = (f"seller {final['seller']:,} == before {before['seller']:,}: {final['seller'] == before['seller']}, "
             f"user {final['user']:,} == before {before['user']:,}: {final['user'] == before['user']}, sum {final['sum']}")
    append("6_refund", event=refunded, entries=ledger.entries, balances=final, state="refunded", check=check)
    print(check)


if __name__ == "__main__":
    main()
