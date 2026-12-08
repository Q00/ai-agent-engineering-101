"""Week 13: one real Round 4 sale, replayed through the course's mock payment layer, end to end, then refunded.

  python3 run.py                                   the default deal (source/공만기-1740-o-e33a0fcaf8d0.json)
  python3 run.py --source source/<file>.json       any deal file made by deal_trace
  python3 run.py --answer n                        the answer typed at the human-confirm prompt (else it asks)
  python3 run.py --via miniapp                     ask the confirm on the team mini app (Y/N card) instead of the console;
                                                   needs ssh to the shop's server (W13_MINIAPP_SSH, W13_MINIAPP_DIR);
                                                   without them it asks on the console, so a grader replays there
  python3 run.py --note "asked the LLM to ..."     one line in logs/recorder.jsonl, nothing else runs

Each run appends one block to logs/transaction-<order>.jsonl (a run_started line, then its steps); earlier blocks
are never rewritten. The steps of a block, one line each, in this order:
  negotiated -> contracted -> routed (mandate checks inside) -> settled -> refund_requested -> refunded -> refund_check
plus two routing-only demos on copies of the contract (over the auto limit -> confirm with a typed y/n; a blocked
seller -> reject), so the gate's three branches all show. mock_payment.py is the lecture's file, unchanged: the extra
mandate rules (period, per-payment cap, revoked) are checked here, before route_payment().
"""
import argparse, json, os, secrets, shlex, subprocess, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mock_payment as mp                                    # noqa: E402  (the lecture's file, unchanged)

DEFAULT = HERE / "source" / "공만기-1740-o-e33a0fcaf8d0.json"
MARKET = "https://market.ourolabs.ai"
MINIAPP_SSH = os.environ.get("W13_MINIAPP_SSH", "")         # the shop server's ssh alias; not in the public repo
MINIAPP_DIR = os.environ.get("W13_MINIAPP_DIR", "")         # its round-4 folder (holds hq/pay_confirm.py)


def ask_miniapp(question, wait=300):
    """The owner answers on the mini app: hq/pay_confirm.py there shows a Y/N card and prints y, n or timeout."""
    if not (MINIAPP_SSH and MINIAPP_DIR):
        raise RuntimeError("W13_MINIAPP_SSH and W13_MINIAPP_DIR are not set")
    cid = "w13-" + secrets.token_hex(4)
    remote = ["sudo", "-u", "market", "/usr/bin/python3", f"{MINIAPP_DIR}/hq/pay_confirm.py",
              "--dir", MINIAPP_DIR, "--id", cid, "--wait", str(wait), "--ask", question]
    cmd = ["ssh", MINIAPP_SSH, " ".join(shlex.quote(x) for x in remote)]   # ssh hands one string to the remote shell
    print(f"waiting for the Y/N button on the mini app ({wait}s): {question}", flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=wait + 60)
    out = (r.stdout.strip().splitlines() or [""])[-1]
    return out, cid


def kst(s):                                                 # "2026-11-30 11:12:13 KST" -> epoch
    return datetime.strptime(s.replace(" KST", "+0900"), "%Y-%m-%d %H:%M:%S%z").timestamp()


def record(row):
    with open(HERE / "logs" / "recorder.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def negotiation(deal):
    """The agreement the contract seals: who named which price, in time order, for the item that was settled."""
    settle = next(l for l in deal["ledger"] if l["kind"] == "settle")
    sku = settle["sku"]
    talk = [t for t in deal["talk"] if kst(t["at"]) <= kst(settle["at"])]
    sellers = [{"at": c["at"], "by": "seller", "price": int(c["offered"]), "haggle_pct": c["haggle_pct"]}
               for c in deal["price_changes"] if c["sku"] == sku and kst(c["at"]) <= kst(settle["at"])]
    lo, hi = min(s["price"] for s in sellers) / 2, max(s["price"] for s in sellers) * 2
    # shortcut: one message may name prices for several items with no label; a buyer price counts for this item only
    # when it is within half to double of what the seller offered for it (12,860 for rice is dropped). Upgrade if the
    # source ever tags each named price with its item.
    buyers = [{"at": t["at"], "by": "buyer", "price": int(p)} for t in talk
              for p in t.get("customer_named_prices") or [] if lo <= p <= hi]
    offers = sorted(buyers + sellers, key=lambda o: (kst(o["at"]), o["by"] == "seller"))
    pay = next(p for p in deal["checkout_payloads"] if p["item"] == sku and p["price"] == settle["amount"])
    return {"step": "negotiated", "order": deal["order"], "buyer": deal["buyer"], "seller": pay["shop"], "sku": sku,
            "item": settle["name"], "grade": settle["grade"], "qty": int(deal.get("qty", 1)), "offers": offers,
            "first_price": sellers[0]["price"], "agreed_price": int(settle["amount"]),
            "turns": len({o["at"] for o in offers}), "hours_left": int(pay["hours_left_at_quote"]),
            "checkout_id": pay["id"], "at": settle["at"]}, settle


def contract_of(neg, settle):
    body = {"schema": "meshkit.transaction-contract/v1", "contract_id": "ct-" + neg["order"],
            "parties": {"buyer": neg["buyer"], "seller": neg["seller"]},
            "item": {"sku": neg["sku"], "name": neg["item"], "grade": neg["grade"], "qty": neg["qty"],
                     "hours_left": neg["hours_left"]},
            "offer": {"unit_price": neg["agreed_price"] // neg["qty"], "total": neg["agreed_price"], "currency": "credits"},
            "agreement": {"first_price": neg["first_price"], "agreed_price": neg["agreed_price"], "turns": neg["turns"]},
            "source": {"market": MARKET, "order": neg["order"], "checkout_hash": settle["checkout_hash"],
                       "settle_tx_hash": settle["tx_hash"] or ""}}
    return seal(body)


def seal(body):
    """The week-11 wrapper: body, its hash, and auth_tags (the platform's demo-key HMAC of the body)."""
    return {"body": body, "hash": mp.digest(body), "auth_tags": {"platform": mp.auth_tag(body)}}


def mandate_check(mandate, contract, at):
    """The mandate rules route_payment() does not read: revoked, period, per-payment cap. Fails -> reject."""
    why = []
    if mandate["revoked"]: why.append("revoked")
    t = kst(at)
    if not datetime.fromisoformat(mandate["valid_from"]).timestamp() <= t < datetime.fromisoformat(mandate["valid_until"]).timestamp():
        why.append("outside the mandate's period")
    if contract["body"]["offer"]["total"] > mandate["per_payment_max"]: why.append("over per_payment_max")
    return why


def route(mandate, contract, at, answer, via="console"):
    why = mandate_check(mandate, contract, at)
    decision = "reject" if why else mp.route_payment(contract, mandate)
    row = {"step": "routed", "contract_id": contract["body"]["contract_id"], "contract_hash": contract["hash"],
           "total": contract["body"]["offer"]["total"], "seller": contract["body"]["parties"]["seller"],
           "decision": decision, "mandate_failures": why}
    if decision == "confirm":                                # risk-proportional: a person types y/n
        asked = f"pay {row['total']} credits to {row['seller']}?"
        where, extra = ("--answer flag" if answer is not None else "prompt"), {}
        if answer is not None:
            a = answer
        elif via == "miniapp":
            try:
                a, cid = ask_miniapp(asked)
                where, extra = "miniapp button", {"miniapp_id": cid}
            except Exception as e:                           # no server or no ssh: fall back to the console, and say so
                a, extra = None, {"miniapp_error": f"{type(e).__name__}: {e}"}
            if a not in ("y", "n"):
                extra.setdefault("miniapp_error", f"no answer from the mini app ({a})")
                a = input(f"mini app did not answer; confirm {row['total']} credits to {row['seller']}? [y/n] ").strip().lower()
        else:
            a = input(f"confirm {row['total']} credits to {row['seller']}? [y/n] ").strip().lower()
        row["human"] = {"asked": asked, "answer": a, "at": time.time(), "typed_at": where, **extra}
        row["execute"] = a == "y"
    else:
        row["execute"] = decision == "auto"
    return row


def refund(ledger, contract, settled_event):
    """Append the opposite entries under the same txn id; nothing is removed. State: settled -> refunded."""
    amount, fee, txn = settled_event["amount"], settled_event["fee"], contract["body"]["contract_id"]
    ledger.post(txn, {"user": amount, "seller": -(amount - fee), "platform": -fee})
    ev = {"schema": "meshkit.transaction-event/v1", "event": "refunded", "contract_id": txn,
          "contract_hash": contract["hash"], "refund_of": settled_event["platform_auth_tag"],
          "amount": amount, "fee": fee, "refunded_at": time.time()}
    ev["platform_auth_tag"] = mp.auth_tag(ev)
    return ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=str(DEFAULT))
    ap.add_argument("--answer", choices=["y", "n"], help="the typed answer at the confirm prompt (default: ask)")
    ap.add_argument("--via", choices=["console", "miniapp"], default="console",
                    help="where the confirm is asked when --answer is not given (miniapp: the Y/N card on the team mini app)")
    ap.add_argument("--note", help="write one line to logs/recorder.jsonl (what the LLM was asked or what was dropped)")
    a = ap.parse_args()
    (HERE / "logs").mkdir(exist_ok=True)
    if a.note:
        record({"kind": "note", "at": time.time(), "text": a.note}); return

    t0 = time.time()
    deal = json.loads(Path(a.source).read_text(encoding="utf-8"))
    mandate = json.loads((HERE / "mandate.json").read_text(encoding="utf-8"))
    out = HERE / "logs" / f"transaction-{deal['order']}.jsonl"
    rows = []
    try:
        neg, settle = negotiation(deal)
        rows.append(neg)
        c = contract_of(neg, settle)
        rows.append({"step": "contracted", **c})
        r = route(mandate, c, neg["at"], a.answer, a.via)
        rows.append(r)
        if not r["execute"]:
            raise RuntimeError(f"not executed: {r['decision']}")
        ledger = mp.Ledger()
        before = {k: ledger.balance(k) for k in ("user", "seller", "platform")}
        ev = mp.settle_and_receipt(ledger, c)
        rows.append({"step": "settled", "event": ev, "entries": list(ledger.entries),
                     "balances": {k: ledger.balance(k) for k in before}, "sum": sum(e["delta"] for e in ledger.entries)})
        rows.append({"step": "refund_requested", "contract_id": c["body"]["contract_id"],
                     "why": "week-13 refund case on the completed trade (mock ledger; the real sale was not refunded)"})
        rev = refund(ledger, c, ev)
        after = {k: ledger.balance(k) for k in before}
        rows.append({"step": "refunded", "event": rev, "entries": list(ledger.entries), "balances": after,
                     "sum": sum(e["delta"] for e in ledger.entries)})
        ok = after["seller"] == before["seller"] and after["user"] == before["user"] and rows[-1]["sum"] == 0
        assert ok, (before, after)
        rows.append({"step": "refund_check", "line": "assert seller_after == seller_before and user_after == user_before and sum == 0",
                     "before": before, "after": after, "result": ok})
        # the gate's other two branches, on copies of the contract: routed only, never settled
        over = json.loads(json.dumps(c["body"])); over["contract_id"] += "-demo-over-limit"
        over["item"]["qty"] = 5; over["offer"]["total"] = over["offer"]["unit_price"] * 5
        oc = seal(over)
        rows.append({"step": "demo_contracted", **oc}); rows.append({**route(mandate, oc, neg["at"], a.answer, a.via), "demo": True})
        blk = json.loads(json.dumps(c["body"])); blk["contract_id"] += "-demo-blocked"; blk["parties"]["seller"] = mandate["blocked"][0]
        bc = seal(blk)
        rows.append({"step": "demo_contracted", **bc}); rows.append({**route(mandate, bc, neg["at"], a.answer), "demo": True})
        result = "ok"
    except Exception as e:                                   # a failed attempt is kept, never hidden
        rows.append({"step": "failed", "error": f"{type(e).__name__}: {e}"})
        result = "failed"
    # append-only: a rerun adds its own block after the earlier runs and never rewrites them. Until 12-01 09:20 this
    # was write_text(), so each rerun replaced the file (the 08:44 and 08:51 runs survive only in git, 04930c6 / b0bff79).
    run_id = f"run-{int(t0 * 1000)}"
    with out.open("a", encoding="utf-8") as f:
        for x in [{"step": "run_started", "run_id": run_id, "at": t0}] + rows:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    human = [x["human"] for x in rows if x.get("human")]
    record({"kind": "attempt", "started": t0, "ended": time.time(), "elapsed_s": round(time.time() - t0, 3),
            "source": Path(a.source).name, "log": out.name, "run_id": run_id, "result": result,
            "steps": [x["step"] for x in rows], "human": human})
    print(f"{result}: {len(rows)} lines -> {out.relative_to(HERE)}")
    sys.exit(0 if result == "ok" else 1)


if __name__ == "__main__":
    main()
