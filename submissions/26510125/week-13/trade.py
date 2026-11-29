"""The pipeline, end to end, written only to an append-only record (logs/trade-record.jsonl, one hash-chained line per step):

    python trade.py trade [--sku G0011e806] [--qty 1] [--budget 22000] [--yes|--no]   negotiation -> contract -> routing -> (person) -> settle -> event
    python trade.py refund --contract <id>                                            reverse entries, settled -> refunded, sums still 0
    python trade.py status                                                            balances, states, Recorder numbers (time per attempt, discard rate, human steps)

The ledger is never stored: every run rebuilds it by replaying the record's ledger lines through mock_payment.Ledger,
so the balances are always the sum of entries. Nothing here edits a line once written.
"""
import argparse, json, sys, time
from pathlib import Path
import mock_payment as mp
import contract as ct

RECORD = Path("logs/trade-record.jsonl")
STATES = {None: {"created"}, "created": {"paid", "rejected", "canceled"}, "paid": {"settled"}, "settled": {"refunded"}}


class Record:
    def __init__(self, path=RECORD):
        self.path = Path(path); self.lines = []
        if self.path.exists():
            self.lines = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def append(self, kind, data):
        prev = self.lines[-1]["hash"] if self.lines else "0" * 64
        line = {"seq": len(self.lines) + 1, "prev": prev, "kind": kind, "ts": time.time(), "data": data}
        line["hash"] = mp.digest(line)
        self.path.parent.mkdir(exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        self.lines.append(line)
        return line

    def ledger(self):
        led = mp.Ledger()
        for l in self.lines:
            if l["kind"] == "ledger":
                led.post(l["data"]["txn"], l["data"]["moves"])
        return led

    def state(self, cid):
        s = None
        for l in self.lines:
            if l["kind"] == "state" and l["data"]["contract_id"] == cid:
                s = l["data"]["to"]
        return s

    def contract(self, cid):
        return next((l["data"] for l in self.lines if l["kind"] == "contract" and l["data"]["body"]["contract_id"] == cid), None)

    def event(self, cid, name):
        return next((l["data"] for l in self.lines if l["kind"] == "event" and l["data"]["contract_id"] == cid and l["data"]["event"] == name), None)


def set_state(rec, cid, to):
    frm = rec.state(cid)
    if to not in STATES.get(frm, set()):
        raise ValueError(f"illegal state change {frm} -> {to}")
    rec.append("state", {"contract_id": cid, "from": frm, "to": to})


def ask_person(question, answer):
    """The routing gate said 'confirm': a person decides. --yes/--no stand in for the prompt in logged runs."""
    if answer is None:
        answer = input(question + " [y/n] ").strip().lower().startswith("y")
    return bool(answer)


def cmd_trade(a):
    rec, t0 = Record(a.record), time.time()
    talk = ct.negotiate(a.sku, a.qty, a.budget)
    neg_hash = mp.digest({"messages": talk["messages"]})
    rec.append("negotiation", {"messages": talk["messages"], "agreement": talk["agreement"], "turns": talk["turns"], "hash": neg_hash})
    if not talk["agreement"]:
        rec.append("attempt", {"outcome": "no_deal", "seconds": round(time.time() - t0, 3)})
        print(f"no deal after {talk['turns']} turns: {talk['messages'][-1]}"); return 1
    w = ct.seal(talk["agreement"], neg_hash); cid = w["body"]["contract_id"]
    rec.append("contract", w); set_state(rec, cid, "created")
    mandate = json.loads(Path(a.mandate).read_text(encoding="utf-8"))
    route = mp.route_payment(w, mandate)
    rec.append("routing", {"contract_id": cid, "decision": route, "amount": w["body"]["offer"]["total"],
                           "mandate": {k: mandate[k] for k in ("auto_limit", "trusted", "blocked")}})
    print(f"contract {cid}: {w['body']['offer']['item']} x{w['body']['offer']['qty']} = {w['body']['offer']['total']:,} credits -> routing {route}")
    if route == "reject":
        set_state(rec, cid, "rejected"); rec.append("attempt", {"outcome": "rejected", "seconds": round(time.time() - t0, 3)}); return 1
    if route == "confirm":
        ok = ask_person(f"{w['body']['offer']['total']:,} credits to {w['body']['parties']['seller']} is above the auto limit. Pay?", a.answer)
        rec.append("human", {"contract_id": cid, "question": "pay above auto_limit", "decision": "yes" if ok else "no"})
        if not ok:
            set_state(rec, cid, "canceled"); rec.append("attempt", {"outcome": "canceled_by_person", "seconds": round(time.time() - t0, 3)}); return 1
    set_state(rec, cid, "paid")
    led = rec.ledger(); before = len(led.entries)
    receipt = mp.settle_and_receipt(led, w)
    moves = {e["acct"]: e["delta"] for e in led.entries[before:]}
    rec.append("ledger", {"txn": cid, "moves": moves, "balances": {k: led.balance(k) for k in ("user", "seller", "platform")}, "sum": sum(moves.values())})
    rec.append("event", receipt); set_state(rec, cid, "settled")
    rec.append("attempt", {"outcome": "settled", "seconds": round(time.time() - t0, 3)})
    print(f"settled: moves {moves} (sum {sum(moves.values())}); event tag {receipt['platform_auth_tag'][:16]}…")
    return 0


def cmd_refund(a):
    rec, t0 = Record(a.record), time.time()
    w, st = rec.contract(a.contract), rec.state(a.contract)
    if not w or st != "settled":
        rec.append("attempt", {"outcome": f"refund_refused:{st}", "contract_id": a.contract, "seconds": round(time.time() - t0, 3)})
        print(f"refund refused: contract {a.contract} is {st}"); return 1
    settled = rec.event(a.contract, "settled")
    led = rec.ledger(); pre = {k: led.balance(k) for k in ("user", "seller", "platform")}
    orig = next(l["data"]["moves"] for l in rec.lines if l["kind"] == "ledger" and l["data"]["txn"] == a.contract)
    reverse = {k: -v for k, v in orig.items()}                       # the original stays; the opposite entries are added
    led.post(a.contract, reverse)
    post = {k: led.balance(k) for k in ("user", "seller", "platform")}
    rec.append("ledger", {"txn": a.contract, "moves": reverse, "balances": post, "sum": sum(reverse.values()), "reverses": "settle"})
    ev = {"schema": "meshkit.transaction-event/v1", "event": "refunded", "contract_id": a.contract, "contract_hash": w["hash"],
          "amount": settled["amount"], "fee": settled["fee"], "refunded_at": time.time()}
    ev["platform_auth_tag"] = mp.auth_tag(ev)
    rec.append("event", ev); set_state(rec, a.contract, "refunded")
    rec.append("attempt", {"outcome": "refunded", "seconds": round(time.time() - t0, 3)})
    # one-line check: after the refund, user and seller are back where they were before this contract settled
    first = next(l["data"]["balances"] for l in rec.lines if l["kind"] == "ledger" and l["data"]["txn"] == a.contract)
    base = {k: first[k] - orig[k] for k in first}
    print(f"[check] user {pre['user']} -> {post['user']} (before trade {base['user']}), seller {pre['seller']} -> {post['seller']} "
          f"(before trade {base['seller']}), sum of all entries {sum(e['delta'] for e in led.entries)}, match={post['user'] == base['user'] and post['seller'] == base['seller']}")
    return 0


def cmd_status(a):
    rec = Record(a.record); led = rec.ledger()
    print("balances:", {k: led.balance(k) for k in ("user", "seller", "platform")}, "| sum of all entries:", sum(e["delta"] for e in led.entries))
    cids = [l["data"]["body"]["contract_id"] for l in rec.lines if l["kind"] == "contract"]
    for c in cids:
        print(f"  {c}: {rec.state(c)}")
    att = [l["data"] for l in rec.lines if l["kind"] == "attempt"]
    if att:
        done = [x for x in att if x["outcome"] in ("settled", "refunded")]
        print(f"Recorder: attempts {len(att)}, discarded {len(att) - len(done)} ({100 * (len(att) - len(done)) / len(att):.0f}%), "
              f"median seconds {sorted(x['seconds'] for x in att)[len(att) // 2]}, human decisions {sum(1 for l in rec.lines if l['kind'] == 'human')}")
    print(f"record: {len(rec.lines)} lines, head {rec.lines[-1]['hash'] if rec.lines else '-'}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--record", default=str(RECORD)); ap.add_argument("--mandate", default="mandate.json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trade"); t.add_argument("--sku", default="G0011e806"); t.add_argument("--qty", type=int, default=1)
    t.add_argument("--budget", type=int, default=22000, help="the user's budget per unit")
    g = t.add_mutually_exclusive_group(); g.add_argument("--yes", dest="answer", action="store_true", default=None); g.add_argument("--no", dest="answer", action="store_false")
    r = sub.add_parser("refund"); r.add_argument("--contract", required=True)
    sub.add_parser("status")
    a = ap.parse_args(argv)
    return {"trade": cmd_trade, "refund": cmd_refund, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
