"""협상 합의 → 계약 → 라우팅 → (사람 확인) → 결제 → 정산 → 이벤트를 한 번에 돌려 거래 기록에 append한다.

    python trade.py --trade T2-tissue              # 한도 초과라 콘솔에서 y/n을 묻는다
    python trade.py --trade T1-pork                # 한도 안, 신뢰 판매자라 자동 집행
    python trade.py --trade T1-pork --seller thisjonghoon-official --log logs/checkpoint_reject.jsonl

입력은 inputs/round4_sales.json이다. Round 4 시장에서 우리 가게가 실제로 판 두 건의 대화와
시장 정산 줄을 옮겨 둔 것이고, 돈의 이동은 mock_payment.Ledger 안에서만 일어난다.
"""
import argparse, hashlib, json, os, sys, time
from datetime import datetime

from mock_payment import Ledger, auth_tag, digest, route_payment, settle_and_receipt
from record import Record, ledger_entries, balances, party_tag

HERE = os.path.dirname(os.path.abspath(__file__))


def load_sale(name):
    with open(os.path.join(HERE, "inputs", "round4_sales.json"), encoding="utf-8") as f:
        for sale in json.load(f):
            if sale["trade"] == name:
                return sale
    raise SystemExit(f"no trade {name} in inputs/round4_sales.json")


def terms(sale):
    """판매 한 건에서 계약에 들어갈 조건을 뽑는다. 정산된 판매는 시장 정산 줄에서, 정산 안 된 판매는 결제서에서."""
    if "market_settle" in sale:
        s = sale["market_settle"]
        return {"order": s["order"], "sku": s["item"], "name": s["name"], "grade": s["grade"], "price": s["amount"],
                "refs": {"market_order": s["order"], "checkout_hash": s["checkout_hash"], "chain_tx": s["tx_hash"]}}
    it, cp = sale["item"], sale["chain_payment"]
    return {"order": sale["checkout"]["id"], "sku": it["sku"], "name": it["name"], "grade": it["grade"],
            "price": sale["price"],
            "refs": {"checkout_id": sale["checkout"]["id"], "checkout_hash": sale["checkout"]["sha256"],
                     "chain_tx": cp["to_shop"]["tx"]}}


def agreement_from(sale, seller):
    """협상 합의문. 손님이 받아들인 마지막 제안의 조건만 뽑는다."""
    t = terms(sale)
    turns = sale["turns"]
    return {
        "buyer": sale["buyer"],
        "seller": seller,
        "sku": t["sku"],
        "name": t["name"],
        "grade": t["grade"],
        "price": t["price"],
        "currency": "credits",
        "accepted_at": turns[-1]["ts"],
        "accepted_by": turns[-1]["from"],
        "accepted_text": turns[-1]["text"],
        "offer_text": turns[-1].get("reply", ""),
    }


def seal(agreement, sale):
    t = terms(sale)
    body = {
        "schema": "meshkit.transaction-contract/v1",
        "contract_id": "ct-" + t["order"],
        "parties": {"buyer": agreement["buyer"], "seller": agreement["seller"]},
        "item": {"sku": agreement["sku"], "name": agreement["name"], "grade": agreement["grade"]},
        "offer": {"total": agreement["price"], "currency": "credits"},
        "agreement_hash": digest(agreement),
        "refs": t["refs"],
        "sealed_at": agreement["accepted_at"],
    }
    return {"body": body, "hash": digest(body),
            "auth_tags": {"buyer": party_tag("buyer", body), "seller": party_tag("seller", body)}}


def in_window(mandate, now):
    lo = datetime.fromisoformat(mandate["valid_from"]).timestamp()
    hi = datetime.fromisoformat(mandate["valid_until"]).timestamp()
    return lo <= now <= hi


def ask_human(question, answer):
    if answer is not None:
        return answer, "--answer flag"
    print(question, end=" ", flush=True)
    return sys.stdin.readline().strip().lower(), "stdin"


def run(args):
    rec = Record(args.log)
    with open(args.mandate, encoding="utf-8") as f:
        mandate = json.load(f)
    m_hash = digest(mandate)
    known = rec.of("mandate")
    if not known or known[-1]["data"]["hash"] != m_hash:
        rec.append("mandate", None, {"mandate": mandate, "hash": m_hash})

    sale = load_sale(args.trade)
    seller = args.seller or sale["seller"]
    txn = "ct-" + terms(sale)["order"]
    started = time.time()

    if rec.contract(txn):
        # 같은 거래를 다시 돌려도 과거 줄은 그대로 두고, 재시도 사실만 남긴다.
        rec.append("attempt", txn, {"trade": args.trade, "outcome": "duplicate_skipped",
                                    "elapsed_s": round(time.time() - started, 4)})
        print(f"[skip] {txn} is already in {args.log}; nothing rewritten")
        return

    def finish(outcome):
        rec.append("attempt", txn, {"trade": args.trade, "outcome": outcome,
                                    "started_at": started, "elapsed_s": round(time.time() - started, 4)})
        print(f"[done] {txn} -> {outcome}")

    # (1) 협상 합의문
    agreement = agreement_from(sale, seller)
    rec.append("negotiation_agreement", txn, {"agreement": agreement, "turns": sale["turns"],
                                              "source": sale["source"]})

    # (2) 계약 wrapper. 여기서 만든 body는 이후 어디서도 고치지 않는다.
    contract = seal(agreement, sale)
    rec.append("contract", txn, contract)
    rec.transition(txn, "created", "contract sealed")

    # (3) 라우팅. 유효 기간은 route_payment 전에 따로 본다.
    now = time.time()
    if not in_window(mandate, now):
        decision, reason = "reject", "mandate outside valid window"
    else:
        decision = route_payment(contract, mandate)
        reason = {"auto": "amount <= auto_limit and seller trusted",
                  "confirm": "over auto_limit or seller not trusted",
                  "reject": "seller blocked"}[decision]
    body = contract["body"]
    rec.append("routing", txn, {
        "decision": decision, "reason": reason, "mandate_hash": m_hash,
        "amount": body["offer"]["total"], "seller": body["parties"]["seller"],
        "auto_limit": mandate["auto_limit"],
        "seller_trusted": body["parties"]["seller"] in mandate["trusted"],
        "seller_blocked": body["parties"]["seller"] in mandate["blocked"],
        "checked_at": now,
    })
    print(f"[route] {txn} {body['offer']['total']} credits to {body['parties']['seller']}: {decision} ({reason})")

    if decision == "reject":
        rec.transition(txn, "cancelled", "routing rejected: " + reason)
        return finish("rejected")

    if decision == "confirm":
        q = (f"[confirm] {body['parties']['buyer']} -> {body['parties']['seller']} "
             f"{body['item']['name']} {body['offer']['total']} credits (auto_limit {mandate['auto_limit']}). 결제할까요? y/n:")
        ans, via = ask_human(q, args.answer)
        rec.append("human_confirm", txn, {"question": q, "answer": ans, "via": via,
                                          "by": args.who, "at": time.time()})
        if ans != "y":
            rec.transition(txn, "cancelled", "human declined")
            return finish("declined")

    # (4) 결제 집행과 정산. 원장은 기록에 남은 항목으로 다시 세운다.
    rec.transition(txn, "paid", "payment executed by user agent (mock)" if decision == "auto"
                   else "payment executed after human confirm (mock)")
    ledger = Ledger()
    ledger.entries = ledger_entries(rec)
    before = len(ledger.entries)

    if "chain_payment" in sale:
        return paid_on_chain(rec, txn, contract, sale, ledger, before, finish)

    event = settle_and_receipt(ledger, contract)
    new = ledger.entries[before:]
    unsigned = {k: v for k, v in event.items() if k != "platform_auth_tag"}
    if auth_tag(unsigned) != event["platform_auth_tag"]:
        raise ValueError("platform auth tag mismatch")
    rec.append("ledger_post", txn, {"entries": new, "sum": sum(e["delta"] for e in new)})
    bal = balances(ledger.entries)
    rec.append("balance_check", txn, {"balances": bal, "sum": sum(bal.values()),
                                      "ok": sum(bal.values()) == 0})

    # (5) 계약 ID·해시와 플랫폼 인증 태그를 담은 이벤트
    rec.append("event", txn, event)
    rec.transition(txn, "settled", "ledger posted, sum 0")
    print(f"[settle] fee {event['fee']}, balances {bal}, sum {sum(bal.values())}")
    finish("settled")


def paid_on_chain(rec, txn, contract, sale, ledger, before, finish):
    """Round 4 시장처럼 손님이 가게와 시장에 직접 송금한 결제. 장부 항목은 체인의 두 송금 금액 그대로다.
    시장이 정산을 거절했으면 상태는 paid에 머물고, 그 사실을 이벤트로 남긴다."""
    cp = sale["chain_payment"]
    shop, market = cp["to_shop"], cp["to_market"]
    paid = shop["credits"] + market["credits"]
    ledger.post(txn, {"user": -paid, "seller": shop["credits"], "platform": market["credits"]})
    new = ledger.entries[before:]
    rec.append("ledger_post", txn, {"entries": new, "sum": sum(e["delta"] for e in new), "basis": "chain",
                                    "transfers": {"seller": shop, "platform": market}})
    bal = balances(ledger.entries)
    rec.append("balance_check", txn, {"balances": bal, "sum": sum(bal.values()), "ok": sum(bal.values()) == 0})
    ev = {"schema": "meshkit.transaction-event/v1", "event": "paid", "contract_id": txn,
          "contract_hash": contract["hash"], "amount": paid,
          "chain": {"network": "maroo-testnet", "status": "confirmed",
                    "txs": [shop["tx"], market["tx"]], "blocks": [shop["block"], market["block"]],
                    "data": shop["data"]},
          "paid_at": sale["turns"][-1]["ts"]}
    ev["platform_auth_tag"] = auth_tag(ev)
    rec.append("event", txn, ev)
    if not cp["settled"]:
        ev2 = {"schema": "meshkit.transaction-event/v1", "event": "settlement_refused", "contract_id": txn,
               "contract_hash": contract["hash"], "amount": paid, "market_ledger": cp["market_ledger"],
               "reason": cp["why_not_settled"]}
        ev2["platform_auth_tag"] = auth_tag(ev2)
        rec.append("event", txn, ev2)
        print(f"[paid] {txn} {paid} credits on chain, settlement refused; state stays paid")
        return finish("paid_not_settled")
    raise NotImplementedError("settled chain payments go through settle_and_receipt")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--trade", required=True)
    p.add_argument("--log", default=os.path.join(HERE, "logs", "transaction_log.jsonl"))
    p.add_argument("--mandate", default=os.path.join(HERE, "mandate.json"))
    p.add_argument("--seller", help="판매자 이름을 바꿔 라우팅 분기를 시험할 때만 쓴다")
    p.add_argument("--answer", choices=["y", "n"], help="사람 확인 답. 없으면 콘솔에서 묻는다")
    p.add_argument("--who", default="Jonghoon (owner, console)")
    run(p.parse_args())
