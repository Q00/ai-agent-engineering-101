"""One trade from start to finish, and its refund.

    python run_trade.py                    the newest saved negotiation -> contract -> routing -> settlement -> record
    python run_trade.py --live             negotiate now with the seller agent first (user_agent.py), then the same
                                           (--want 사과 --target 5800 --budget 7000 sets what the user's agent asks for)
    python run_trade.py --refund last      refund the last settled contract (or --refund <contract_id>)
    python run_trade.py --status           every contract's state and the three balances

    --negotiation FILE   a saved negotiation instead of the newest one under logs/
    --mandate FILE       the user's payment mandate (default mandate.json)
    --record FILE        the append-only record (default logs/trade-record.jsonl)

Steps of a trade, each one line in the record, in this order:
  1 negotiation   the turns and the agreement the two agents reached
  2 contract      the agreement sealed as meshkit.transaction-contract/v1 (body, hash, tags); never changed afterwards
  3 routing       route_payment(contract, mandate): auto, confirm (a person answers at the terminal) or reject
  4 settlement    the three ledger entries and the balances; their sum must be 0
  5 event         the meshkit.transaction-event/v1 "settled" event with the contract id, hash and the platform's tag
The payment layer is mock_payment.py from the lecture, unchanged. No real money moves.
"""
import argparse
import hashlib
import hmac
import json
import sys
import time
from pathlib import Path

import user_agent
from contract import check_contract, make_contract
from mock_payment import auth_tag, canonical, route_payment, settle_and_receipt
from record import Record, balances
from refund import refund_and_receipt

HERE = Path(__file__).resolve().parent


def say(step, text):
    print(f"[{step}] {text}")


def newest_negotiation():
    for p in sorted((HERE / "logs").glob("negotiation-*.json"), reverse=True):
        if json.loads(p.read_text(encoding="utf-8"))["agreement"].get("agreed"):
            return p
    raise SystemExit("no saved negotiation with an agreement under logs/; run with --live")


def ask_human(question):
    """The yes the mandate asks for above its limit. Without a terminal nobody is there to say it, so the answer is no."""
    if not sys.stdin.isatty():
        return {"asked": True, "present": False, "answer": None}
    return {"asked": True, "present": True, "answer": input(question + " [y/N] ").strip().lower()}


def tag_ok(event):
    return hmac.compare_digest(auth_tag({k: v for k, v in event.items() if k != "platform_auth_tag"}), event["platform_auth_tag"])


def trade(rec, nego, mandate):
    ag = nego["agreement"]
    if not ag.get("agreed"):
        say("1 negotiation", "no deal: " + str(ag.get("why")))
        return 1
    transcript_sha256 = hashlib.sha256(canonical(nego["turns"])).hexdigest()
    signed = make_contract(ag, transcript_sha256)
    cid = signed["body"]["contract_id"]
    if rec.state(cid) is not None:
        say("stop", f"{cid} is already in the record (state {rec.state(cid)}): one agreement is paid once")
        return 2
    before = balances(rec.ledger())

    rec.append("negotiation", cid, "negotiated", {"goal": nego["goal"], "endpoint": nego["endpoint"], "turns": nego["turns"],
                                                 "transcript_sha256": transcript_sha256, "agreement": ag})
    say("1 negotiation", ag["statement"])

    problems = check_contract(signed)
    if problems:
        say("2 contract", "not sealed: " + "; ".join(problems))
        return 1
    rec.append("contract", cid, "contracted", signed)
    say("2 contract", f"{cid}  hash {signed['hash']}  tags: user ok, seller ok")

    total, seller = signed["body"]["offer"]["total"], signed["body"]["parties"]["seller"]
    decision = route_payment(signed, mandate)
    human, execute = None, decision == "auto"
    if decision == "confirm":
        human = ask_human(f"{total:,} credits to {seller} is outside what the mandate lets the agent pay alone. Pay?")
        execute = human["answer"] in ("y", "yes")
    state = "routed" if execute else ("rejected" if decision == "reject" else "declined")
    rec.append("routing", cid, state, {"mandate": mandate, "decision": decision, "amount": total, "seller": seller,
                                       "human": human, "executed": execute})
    why = {"auto": f"{total:,} <= auto_limit {mandate['auto_limit']:,} and {seller} is trusted",
           "confirm": ("a person said " + str(human["answer"]) if human and human["present"] else "nobody at the terminal to say yes"),
           "reject": f"{seller} is on the blocked list"}[decision]
    say("3 routing", f"{decision} ({why}) -> {'pay' if execute else 'not paid, nothing posted'}")
    if not execute:
        return 3

    led = rec.ledger()
    n0 = len(led.entries)
    event = settle_and_receipt(led, signed)                 # the lecture's layer: posts 3 entries, returns the event
    after = balances(led)
    if after["sum"] != 0 or not tag_ok(event) or event["contract_hash"] != signed["hash"]:
        raise SystemExit("settlement is not sound; nothing recorded")
    rec.append("ledger", cid, "settled", {"entries": led.entries[n0:], "balances_before": before, "balances_after": after})
    for e in led.entries[n0:]:
        say("4 settlement", f"{e['acct']:8} {e['delta']:+,}")
    say("4 settlement", f"balances user {after['user']:,}  seller {after['seller']:,}  platform {after['platform']:,}  sum {after['sum']}")
    rec.append("event", cid, "settled", event)
    say("5 event", f"{event['schema']} {event['event']} contract {event['contract_id']} hash {event['contract_hash'][:16]}… "
                   f"amount {event['amount']:,} fee {event['fee']:,} tag {event['platform_auth_tag'][:16]}… (tag verified)")
    return 0


def refund(rec, which):
    cid = which
    if which == "last":
        settled = [x["contract_id"] for x in rec.lines if x["kind"] == "event" and x["data"]["event"] == "settled"
                   and rec.state(x["contract_id"]) == "settled"]
        if not settled:
            say("refund", "no settled contract to refund")
            return 2
        cid = settled[-1]
    if rec.state(cid) != "settled":
        say("refund", f"refused: {cid} is in state {rec.state(cid)}, only a settled contract can be refunded; nothing appended")
        return 2
    signed, settled_event = rec.find(cid, "contract"), rec.find(cid, "event", "settled")
    before_trade = rec.find(cid, "ledger")["balances_before"]
    led = rec.ledger()
    first = next(i for i, e in enumerate(led.entries) if e["txn"] == cid)
    others = {a: sum(e["delta"] for e in led.entries[first:] if e["txn"] != cid and e["acct"] == a) for a in ("user", "seller", "platform")}
    after_settlement = balances(led)
    n0 = len(led.entries)
    event = refund_and_receipt(led, signed, settled_event)
    after = balances(led)
    net = {a: sum(e["delta"] for e in led.entries if e["txn"] == cid and e["acct"] == a) for a in ("user", "seller", "platform")}
    check = {"seller_back": after["seller"] == before_trade["seller"] + others["seller"],
             "user_back": after["user"] == before_trade["user"] + others["user"],
             "contract_net_zero": not any(net.values()), "sum_zero": after["sum"] == 0}
    if not all(check.values()) or not tag_ok(event):
        raise SystemExit(f"refund is not sound ({check}); nothing recorded")
    rec.append("ledger", cid, "refunded", {"entries": led.entries[n0:], "balances_before_trade": before_trade,
                                           "balances_after_settlement": after_settlement, "balances_after_refund": after,
                                           "other_contracts_since": others, "check": check})
    for e in led.entries[n0:]:
        say("refund", f"{e['acct']:8} {e['delta']:+,}   (appended; the settlement's entries stay)")
    rec.append("event", cid, "refunded", event)
    say("refund", f"{event['schema']} {event['event']} contract {cid} tag {event['platform_auth_tag'][:16]}… state settled -> refunded")
    moved = "" if not any(others.values()) else f" (+ {others} from other contracts since)"
    say("check", f"seller after refund {after['seller']:,} == before the trade {before_trade['seller']:,}{moved}: {check['seller_back']} | "
                 f"user after refund {after['user']:,} == before the trade {before_trade['user']:,}: {check['user_back']} | "
                 f"ledger sum {after['sum']} == 0: {check['sum_zero']}")
    return 0


def status(rec):
    ids = []
    for x in rec.lines:
        if x["contract_id"] not in ids:
            ids.append(x["contract_id"])
    for cid in ids:
        c = rec.find(cid, "contract")
        print(f"{cid}  {rec.state(cid):10}  {c['body']['offer']['total']:>8,}  {c['body']['offer']['name']}" if c else f"{cid}  {rec.state(cid)}")
    b = balances(rec.ledger())
    print(f"lines {len(rec.lines)}  entries {len(rec.ledger().entries)}  user {b['user']:,}  seller {b['seller']:,}  platform {b['platform']:,}  sum {b['sum']}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--shop-url")
    ap.add_argument("--want", default=user_agent.GOAL["want"])
    ap.add_argument("--target", type=int, default=user_agent.GOAL["target"])
    ap.add_argument("--budget", type=int, default=user_agent.GOAL["budget"])
    ap.add_argument("--negotiation")
    ap.add_argument("--mandate", default=str(HERE / "mandate.json"))
    ap.add_argument("--record", default=str(HERE / "logs" / "trade-record.jsonl"))
    ap.add_argument("--refund")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    print(f"[start] {time.strftime('%Y-%m-%d %H:%M:%S %Z')}  record {Path(a.record).name}  mandate {Path(a.mandate).name}")
    rec = Record(a.record)
    if a.status:
        code = status(rec)
    elif a.refund:
        code = refund(rec, a.refund)
    else:
        if a.live:
            url = a.shop_url or user_agent.shop_url()
            say("1 negotiation", f"live with the seller agent at {url}")
            nego = user_agent.negotiate(url, {"want": a.want, "target": a.target, "budget": a.budget})
            path = HERE / "logs" / f"negotiation-{time.strftime('%m%d-%H%M%S')}.json"
            path.write_text(json.dumps(nego, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        else:
            path = Path(a.negotiation) if a.negotiation else newest_negotiation()
            nego = json.loads(path.read_text(encoding="utf-8"))
        say("1 negotiation", f"from {path.name}")
        code = trade(rec, nego, json.loads(Path(a.mandate).read_text(encoding="utf-8")))
    print(f"[end] exit {code}  {time.time() - t0:.2f} s  record lines {len(rec.lines)}")
    return code


if __name__ == "__main__":
    sys.exit(main())
