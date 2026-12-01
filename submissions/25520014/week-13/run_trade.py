"""협상 -> 계약 -> 라우팅 -> 결제·정산 -> 기록, 그리고 환불.

  python run_trade.py trade --scenario rice                 # 한도 안 -> auto -> settled
  python run_trade.py trade --scenario cooker               # 한도 초과 -> 사람에게 y/n을 묻는다
  python run_trade.py trade --scenario cooker --confirm n   # 같은 것, 답을 인자로
  python run_trade.py refund --contract-id <id>             # settled -> refunded
  python run_trade.py status
  python run_trade.py demo --dir <새 폴더>                   # 위 전부 + verify를 새 기록에 한 번에

기본 기록 파일은 logs/trade-record.jsonl. 표준 라이브러리만 쓴다.
"""
import argparse
import contextlib
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone

import contract
import negotiate
import settlement
from mock_payment import digest, auth_tag, settle_and_receipt
from record import Record

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RECORD = os.path.join(HERE, "logs", "trade-record.jsonl")
KST = timezone(timedelta(hours=9))
BUYER = "user.25520014"
ACCOUNTS = ("user", "seller", "platform")


def say(msg: str = "") -> None:
    print(msg, flush=True)


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def balances(ledger) -> dict:
    return {a: ledger.balance(a) for a in ACCOUNTS}


def set_state(rec: Record, cid: str, new: str, why: str) -> None:
    cur = rec.state(cid)
    settlement.transition(cur, new)          # 불법 전이면 예외
    rec.append("state", {"contract_id": cid, "from": cur, "to": new, "why": why})
    say(f"[state] {cid}: {cur} -> {new} ({why})")


def load_mandate() -> dict:
    with open(os.path.join(HERE, "mandate.json"), encoding="utf-8") as f:
        return json.load(f)


def cmd_trade(rec: Record, scenario: str, confirm: str | None) -> str | None:
    now = datetime.now(KST)
    say(f"=== trade: scenario {scenario}, record {os.path.basename(rec.path)} ===")

    # (1) 협상 합의문
    neg = negotiate.negotiate(scenario, BUYER)
    for r in neg["rounds"]:
        say(f"[negotiate] round {r['round']} {r['by']}: "
            + ", ".join(f"{k} {v}" for k, v in r.items() if k not in ("round", "by")))
    if not neg["deal"]:
        rec.append("negotiation", neg)
        say(f"[negotiate] no deal: {neg['closed_by']}")
        return None
    neg["agreement_hash"] = digest(neg["agreement"])
    rec.append("negotiation", neg)
    say(f"[1 agreement] {dump(neg['agreement'])}")

    # (2) 계약 wrapper
    cid = f"ctr-{now.strftime('%Y%m%dT%H%M%S')}-{scenario}-{secrets.token_hex(2)}"
    body = contract.make_body(cid, neg["agreement"], BUYER, neg["agreement"]["seller"],
                              now.isoformat(timespec="seconds"))
    signed = contract.seal(body)
    problems = contract.check(signed)
    if problems:
        raise SystemExit(f"contract check failed: {problems}")
    rec.append("contract", signed)
    say(f"[2 contract] {dump(signed)}")
    set_state(rec, cid, "created", "contract sealed")

    # (3) 라우팅
    mandate = load_mandate()
    routing = settlement.route(signed, mandate, now)
    rec.append("routing", {"contract_id": cid, "contract_hash": signed["hash"],
                           "mandate": mandate, "mandate_hash": digest(mandate),
                           "evaluated_at": now.isoformat(timespec="seconds"), **routing})
    say(f"[3 routing] decision {routing['decision']}: {routing['reason']}")

    if routing["decision"] == "reject":
        set_state(rec, cid, "cancelled", f"routing reject: {routing['reason']}")
        return cid
    if routing["decision"] == "confirm":
        if confirm is None:
            answer = input(f"[confirm] {body['offer']['item']} {body['offer']['total']} credits "
                           f"to {body['parties']['seller']}. pay? [y/n] ").strip().lower()
            source = "stdin"
        else:
            answer, source = confirm.lower(), "--confirm flag"
            say(f"[confirm] {body['offer']['total']} credits, answer {answer} ({source})")
        rec.append("human_confirm", {"contract_id": cid, "answer": answer, "source": source,
                                     "at": datetime.now(KST).isoformat(timespec="seconds")})
        if answer != "y":
            set_state(rec, cid, "cancelled", "human declined at confirm")
            return cid

    # 결제 집행 -> 정산 (mock에서는 ledger.post 한 번)
    set_state(rec, cid, "paid", f"routing {routing['decision']}")
    ledger = rec.ledger()
    before = balances(ledger)
    n0 = len(ledger.entries)
    receipt = settle_and_receipt(ledger, signed)
    posted = ledger.entries[n0:]
    after = balances(ledger)
    total = sum(e["delta"] for e in ledger.entries)
    rec.append("ledger_post", {"contract_id": cid, "txn_id": cid, "kind": "settle",
                               "moves": {e["acct"]: e["delta"] for e in posted},
                               "entries": posted, "balances_before": before,
                               "balances_after": after, "sum_all_entries": total})
    say("[4 ledger] entries posted for " + cid)
    for e in posted:
        say(f"           {e['acct']:<8} {e['delta']:>+10}")
    say(f"[4 ledger] balances after: {after}, sum {sum(after.values())}, "
        f"sum of all entries {total}")
    if total != 0:
        raise SystemExit("ledger does not sum to 0")

    # (5) 이벤트
    ok_tag = receipt["platform_auth_tag"] == auth_tag(
        {k: v for k, v in receipt.items() if k != "platform_auth_tag"})
    ok_ref = receipt["contract_id"] == cid and receipt["contract_hash"] == signed["hash"]
    rec.append("event", receipt)
    say(f"[5 event] {dump(receipt)}")
    say(f"[5 event] platform_auth_tag ok={ok_tag}, refers to contract id+hash ok={ok_ref}")
    set_state(rec, cid, "settled", "settled event appended")
    return cid


def cmd_refund(rec: Record, cid: str, reason: str) -> None:
    say(f"=== refund: {cid} ===")
    c = rec.find("contract", cid)
    ev = rec.find("event", cid, event="settled")
    if c is None or ev is None:
        raise SystemExit(f"no settled trade {cid} in the record")
    cur = rec.state(cid)
    try:
        settlement.transition(cur, "refunded")
    except settlement.IllegalTransition as e:
        rec.append("refused", {"contract_id": cid, "action": "refund",
                               "reason": f"illegal transition {e}"})
        say(f"[refund] refused: illegal transition {e}. nothing posted.")
        return
    settle_post = rec.find("ledger_post", cid, kind="settle")["data"]
    ledger = rec.ledger()
    n0 = len(ledger.entries)
    event = settlement.refund(ledger, c["data"], ev["data"], reason)
    posted = ledger.entries[n0:]
    after = balances(ledger)
    total = sum(e["delta"] for e in ledger.entries)
    rec.append("ledger_post", {"contract_id": cid, "txn_id": cid, "kind": "refund",
                               "moves": {e["acct"]: e["delta"] for e in posted},
                               "entries": posted, "balances_before": settle_post["balances_after"],
                               "balances_after": after, "sum_all_entries": total})
    say("[refund ledger] opposite entries appended, same txn_id " + cid)
    for e in posted:
        say(f"           {e['acct']:<8} {e['delta']:>+10}")
    entries_for_cid = [e for e in ledger.entries if e["txn"] == cid]
    say(f"[refund ledger] entries with txn {cid}: {len(entries_for_cid)} "
        f"(3 settle + 3 refund, nothing deleted), sum of all entries {total}")
    rec.append("event", event)
    say(f"[refund event] {dump(event)}")
    set_state(rec, cid, "refunded", reason)

    pre = settle_post["balances_before"]
    match = after["user"] == pre["user"] and after["seller"] == pre["seller"]
    check = {"contract_id": cid,
             "user_before_trade": pre["user"], "user_after_refund": after["user"],
             "seller_before_trade": pre["seller"], "seller_after_refund": after["seller"],
             "sum_all_entries": total, "match": match}
    rec.append("check", check)
    say(f"[check] user {pre['user']} before trade -> {after['user']} after refund, "
        f"seller {pre['seller']} -> {after['seller']}, sum of all entries {total}, match={match}")


def cmd_status(rec: Record) -> None:
    led = rec.ledger()
    say(f"[status] {len(rec.lines)} record lines, head {rec.lines[-1]['hash'] if rec.lines else '-'}")
    say(f"[status] balances {balances(led)}, sum of all entries {sum(e['delta'] for e in led.entries)}")
    seen = []
    for line in rec.lines:
        if line["kind"] == "state" and line["data"]["contract_id"] not in seen:
            seen.append(line["data"]["contract_id"])
    for cid in seen:
        say(f"[status] {cid}: {rec.state(cid)}")


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)

    def flush(self):
        for st in self.streams:
            st.flush()


def cmd_demo(out_dir: str) -> int:
    import verify
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "trade-record.jsonl")
    if os.path.exists(path):
        raise SystemExit(f"{path} exists; demo starts a fresh record, pick a new --dir")
    with open(os.path.join(out_dir, "run.txt"), "w", encoding="utf-8") as log, \
            contextlib.redirect_stdout(Tee(sys.stdout, log)):
        rec = Record(path)
        cmd_trade(rec, "eggs", None)
        say()
        cid = cmd_trade(rec, "rice", None)
        say()
        cmd_trade(rec, "cooker", "n")
        say()
        cmd_trade(rec, "blocked", None)
        say()
        cmd_refund(rec, cid, "customer returned the rice unopened")
        say()
        cmd_refund(rec, cid, "second refund attempt (must be refused)")
        say()
        cmd_status(rec)
    with open(os.path.join(out_dir, "verify.txt"), "w", encoding="utf-8") as log, \
            contextlib.redirect_stdout(Tee(sys.stdout, log)):
        return verify.main([path])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--record", default=DEFAULT_RECORD)
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trade")
    t.add_argument("--scenario", choices=sorted(negotiate.SCENARIOS), required=True)
    t.add_argument("--confirm", choices=["y", "n"])
    r = sub.add_parser("refund")
    r.add_argument("--contract-id", required=True)
    r.add_argument("--reason", default="customer returned the item")
    sub.add_parser("status")
    d = sub.add_parser("demo")
    d.add_argument("--dir", required=True)
    a = p.parse_args(argv)
    if a.cmd == "demo":
        return cmd_demo(a.dir)
    rec = Record(a.record)
    if a.cmd == "trade":
        cmd_trade(rec, a.scenario, a.confirm)
    elif a.cmd == "refund":
        cmd_refund(rec, a.contract_id, a.reason)
    else:
        cmd_status(rec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
