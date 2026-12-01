"""Third-party verifier. Reads only the logs, mandate.json, the schemas and the demo keys.

It does not import miniapp/: every rule (canonical JSON, hashes, HMAC tags, routing, fee, ledger,
state machine) is re-implemented here, so a TA can replay the trade without trusting run.py.

    uv run python verify.py                       # logs/e2e.jsonl + logs/refund.jsonl
    uv run python verify.py --e2e X --refund Y    # any other copy (e.g. a tampered one)

Exit code 0 when every check passes, 1 otherwise.
"""

import argparse
import datetime as dt
import hashlib
import hmac
import json
import sys
from pathlib import Path

import jsonschema

HERE = Path(__file__).resolve().parent
GENESIS = "0" * 64
ALLOWED = {
    None: {"created"},
    "created": {"pending", "cancelled"},
    "pending": {"settled", "cancelled"},
    "settled": {"refunded"},
    "refunded": set(),
    "cancelled": set(),
}


def canonical(x) -> bytes:
    return json.dumps(
        x, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def digest(x) -> str:
    return hashlib.sha256(canonical(x)).hexdigest()


def tag(key: str, x) -> str:
    return hmac.new(key.encode("utf-8"), canonical(x), hashlib.sha256).hexdigest()


class Report:
    def __init__(self):
        self.n = 0
        self.failed = []

    def check(self, name: str, ok: bool, detail: str = ""):
        self.n += 1
        if not ok:
            self.failed.append(name)
        print(
            f"{'PASS' if ok else 'FAIL'}  {name}"
            + (f"  ({detail})" if detail and not ok else "")
        )
        return ok


def read_jsonl(path: Path) -> list:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def route(contract: dict, mandate: dict, spent: int, now_iso: str) -> tuple:
    body = contract["body"]
    amount, seller = body["offer"]["total"], body["parties"]["seller"]
    now = dt.datetime.fromisoformat(now_iso)
    checks = {
        "not_revoked": not mandate["revoked"],
        "within_validity": dt.datetime.fromisoformat(mandate["valid_from"])
        <= now
        <= dt.datetime.fromisoformat(mandate["expires_at"]),
        "seller_not_blocked": seller not in mandate["blocked"],
        "seller_in_allowed_targets": seller in mandate["allowed_targets"],
        "amount_le_per_tx_max": amount <= mandate["per_tx_max"],
        "session_total_ok": spent + amount <= mandate["session_total_limit"],
        "amount_le_auto_limit": amount <= mandate["auto_limit"],
        "seller_trusted": seller in mandate["trusted"],
    }
    hard = [
        "not_revoked",
        "within_validity",
        "seller_not_blocked",
        "seller_in_allowed_targets",
        "amount_le_per_tx_max",
        "session_total_ok",
    ]
    if not all(checks[k] for k in hard):
        return "reject", checks
    if checks["amount_le_auto_limit"] and checks["seller_trusted"]:
        return "auto", checks
    return "confirm", checks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--e2e", default=str(HERE / "logs" / "e2e.jsonl"))
    ap.add_argument("--refund", default=str(HERE / "logs" / "refund.jsonl"))
    ap.add_argument("--mandate", default=str(HERE / "mandate.json"))
    ap.add_argument("--keys", default=str(HERE / "config" / "demo_keys.json"))
    args = ap.parse_args()

    r = Report()
    mandate = json.loads(Path(args.mandate).read_text(encoding="utf-8"))
    keys = json.loads(Path(args.keys).read_text(encoding="utf-8"))
    c_schema = json.loads(
        (HERE / "schemas" / "transaction-contract.v1.schema.json").read_text(
            encoding="utf-8"
        )
    )
    e_schema = json.loads(
        (HERE / "schemas" / "transaction-event.v1.schema.json").read_text(
            encoding="utf-8"
        )
    )
    e2e, rf = read_jsonl(Path(args.e2e)), read_jsonl(Path(args.refund))

    # -- 1. hash chain over both files (append-only record) --
    print("== hash chain")
    prev, seq, chain_ok = GENESIS, 1, True
    for rec in e2e + rf:
        body = {k: v for k, v in rec.items() if k != "record_hash"}
        if (
            rec["prev_hash"] != prev
            or rec["seq"] != seq
            or digest(body) != rec["record_hash"]
        ):
            chain_ok = False
            r.check(
                f"record seq {rec['seq']} ({rec['step']} {rec['kind']}) chained and unmodified",
                False,
                "prev_hash, seq or record_hash mismatch",
            )
        prev, seq = rec["record_hash"], seq + 1
    r.check(
        f"{len(e2e)} + {len(rf)} records form one unbroken sha256 chain from genesis",
        chain_ok,
    )

    # -- 2. run meta binds the published configuration --
    print("== run meta")
    meta = e2e[0]["payload"]
    r.check("first record is run-meta", e2e[0]["kind"] == "run-meta")
    r.check(
        "mandate.json hash matches the run", meta.get("mandate_hash") == digest(mandate)
    )
    r.check(
        "contract schema hash matches the run",
        meta.get("contract_schema_hash") == digest(c_schema),
    )
    r.check(
        "event schema hash matches the run",
        meta.get("event_schema_hash") == digest(e_schema),
    )
    r.check(
        "demo key file hash matches the run", meta.get("demo_keys_hash") == digest(keys)
    )
    print(
        f"      seed {meta.get('seed')}, clock start {meta.get('clock_start')}, llm calls {meta.get('llm_calls')}"
    )

    # -- 3. replay each trade in order --
    state, ledger, spent_open = {}, [], {}
    contracts, settled_events = {}, {}
    trades = {}
    for rec in e2e[1:]:
        if rec["step"].startswith("T"):
            trades.setdefault(rec["step"].split(".")[0], []).append(rec)

    def move(cid, to):
        frm = state.get(cid)
        ok = to in ALLOWED[frm]
        state[cid] = to if ok else frm
        return frm, ok

    for tname, recs in trades.items():
        print(f"== trade {tname}")
        kinds = [x["kind"] for x in recs]
        steps = [int(x["step"].split(".")[1]) for x in recs]
        r.check(
            f"{tname}: steps 1->5 appear in order",
            steps == sorted(steps) and sorted(set(steps)) == [1, 2, 3, 4, 5],
            str(steps),
        )
        by = lambda k: [x["payload"] for x in recs if x["kind"] == k]  # noqa: E731
        ag, ct, rt, lg, ev = (
            by("negotiation-agreement"),
            by("transaction-contract"),
            by("routing"),
            by("ledger"),
            by("transaction-event"),
        )
        if not (len(ag) == len(ct) == len(rt) == len(lg) == len(ev) == 1):
            r.check(
                f"{tname}: one agreement, contract, routing, ledger and event",
                False,
                str(kinds),
            )
            continue
        ag, ct, rt, lg, ev = ag[0], ct[0], rt[0], lg[0], ev[0]

        # (1) agreement
        r.check(
            f"{tname}(1) agreement_hash recomputes",
            digest({k: v for k, v in ag.items() if k != "agreement_hash"})
            == ag["agreement_hash"],
        )
        last, offers = (
            ag["turns"][-1],
            [t for t in ag["turns"] if t["type"] in ("ask", "bid")],
        )
        other = [t for t in offers if t["by"] != last["by"]][-1]
        r.check(
            f"{tname}(1) accepted price is the other side's standing offer",
            last["type"] == "accept"
            and last["price"] == other["price"] == ag["agreed_unit_price"],
        )
        r.check(
            f"{tname}(1) agreed_total = unit price x qty",
            ag["agreed_total"] == ag["agreed_unit_price"] * ag["qty"],
        )

        # (2) contract wrapper
        b = ct["body"]
        cid = b["contract_id"]
        try:
            jsonschema.validate(ct, c_schema)
            valid = True
        except jsonschema.ValidationError as err:
            valid = False
            print("      ", err.message)
        r.check(
            f"{tname}(2) wrapper validates against meshkit.transaction-contract/v1",
            valid,
        )
        r.check(
            f"{tname}(2) contract hash = sha256(canonical(body))",
            digest(b) == ct["hash"],
        )
        r.check(
            f"{tname}(2) buyer auth tag verifies",
            hmac.compare_digest(tag(keys["buyer"], b), ct["auth_tags"]["buyer"]),
        )
        r.check(
            f"{tname}(2) seller auth tag verifies",
            hmac.compare_digest(
                tag(keys[b["parties"]["seller"]], b), ct["auth_tags"]["seller"]
            ),
        )
        r.check(
            f"{tname}(2) contract matches the agreement (id, parties, item, total)",
            cid == "ctr-" + ag["agreement_hash"][:16]
            and b["negotiation"]["agreement_hash"] == ag["agreement_hash"]
            and b["parties"]["buyer"] == ag["buyer"]
            and b["parties"]["seller"] == ag["seller"]
            and b["item"] == ag["item"]
            and b["offer"]["total"] == ag["agreed_total"],
        )
        r.check(
            f"{tname}(2) contract refers to this mandate",
            b["mandate_ref"]
            == {"mandate_id": mandate["mandate_id"], "mandate_hash": digest(mandate)},
        )
        contracts[cid] = ct

        # (3) routing, re-derived from mandate.json
        spent = sum(spent_open.values())
        decision, checks = route(ct, mandate, spent, rt["evaluated_at"])
        r.check(
            f"{tname}(3) routing decision re-derived from mandate.json: {decision}",
            decision == rt["decision"] and checks == rt["checks"],
            f"log says {rt['decision']}",
        )
        r.check(
            f"{tname}(3) spent_so_far re-derived from the log ({spent})",
            rt["spent_so_far"] == spent,
        )
        confirms = by("human-confirm")
        if decision == "confirm":
            r.check(
                f"{tname}(3) confirm route has a human y before pending",
                len(confirms) == 1
                and confirms[0]["answer"] == "y"
                and kinds.index("human-confirm") < kinds.index("ledger"),
            )
            print(
                f"      human confirm channel: {confirms[0]['channel'] if confirms else None}"
            )
        else:
            r.check(f"{tname}(3) auto route has no human-confirm record", not confirms)

        # state transitions recorded in the log, in order
        trans_ok = True
        for x in recs:
            if x["kind"] == "state":
                frm, ok = move(x["payload"]["contract_id"], x["payload"]["to"])
                trans_ok &= ok and frm == x["payload"]["from"]
        r.check(
            f"{tname} state created -> pending is legal and in order",
            trans_ok and state.get(cid) == "pending",
        )

        # (4) ledger: replay new entries onto our own ledger
        fee = round(b["offer"]["total"] * b["terms"]["fee_rate"])
        p = b["parties"]
        want = {
            p["buyer"]: -b["offer"]["total"],
            p["seller"]: b["offer"]["total"] - fee,
            p["platform"]: fee,
        }
        got = {e["acct"]: e["delta"] for e in lg["new_entries"]}
        r.check(
            f"{tname}(4) entries are buyer -total, seller +(total-fee), platform +fee (fee {fee})",
            got == want
            and all(
                e["txn"] == cid and e["kind"] == "payment" for e in lg["new_entries"]
            ),
        )
        r.check(
            f"{tname}(4) new entries sum to 0",
            sum(e["delta"] for e in lg["new_entries"]) == 0 == lg["new_entries_sum"],
        )
        r.check(
            f"{tname}(4) earlier entries unchanged (append-only snapshot)",
            lg["all_entries"][: len(ledger)] == ledger
            and lg["all_entries"][len(ledger) :] == lg["new_entries"],
        )
        ledger = [dict(e) for e in lg["all_entries"]]
        totals = {}
        for e in ledger:
            if e["txn"] == cid:
                totals[e["acct"]] = totals.get(e["acct"], 0) + e["delta"]
        bal = {}
        for e in ledger:
            bal[e["acct"]] = bal.get(e["acct"], 0) + e["delta"]
        r.check(
            f"{tname}(4) three contract accounts {list(totals.values())} sum to 0",
            totals == lg["contract_account_totals"] and sum(totals.values()) == 0,
        )
        r.check(
            f"{tname}(4) all-account balances re-derived and sum to 0",
            bal == lg["balances_all_accounts"] and sum(bal.values()) == 0,
        )

        # (5) event
        try:
            jsonschema.validate(ev, e_schema)
            valid = True
        except jsonschema.ValidationError as err:
            valid = False
            print("      ", err.message)
        r.check(
            f"{tname}(5) event validates against meshkit.transaction-event/v1", valid
        )
        r.check(
            f"{tname}(5) platform auth tag verifies",
            hmac.compare_digest(
                tag(
                    keys["platform"],
                    {k: v for k, v in ev.items() if k != "platform_auth_tag"},
                ),
                ev["platform_auth_tag"],
            ),
        )
        r.check(
            f"{tname}(5) event points at this contract id and hash, amounts and entries",
            ev["event"] == "settled"
            and ev["contract_id"] == cid
            and ev["contract_hash"] == ct["hash"]
            and ev["amount"] == b["offer"]["total"]
            and ev["fee"] == fee
            and ev["ledger_entry_ids"] == [e["id"] for e in lg["new_entries"]],
        )
        frm, ok = move(cid, "settled")
        r.check(
            f"{tname}(5) state pending -> settled",
            ok
            and frm == "pending"
            and ev["state_from"] == "pending"
            and ev["state_to"] == "settled",
        )
        settled_events[cid] = ev
        spent_open[cid] = b["offer"]["total"]

    summary = e2e[-1]
    r.check(
        "e2e summary states match the replay",
        summary["kind"] == "summary" and summary["payload"]["states"] == state,
    )

    # -- 4. refund --
    print("== refund")
    k = {x["kind"]: x["payload"] for x in rf}
    r.check(
        "refund log order: request, ledger, event, balance-check, second attempt",
        [x["kind"] for x in rf]
        == [
            "refund-request",
            "ledger",
            "transaction-event",
            "balance-check",
            "second-refund-attempt",
        ],
    )
    req, lg, ev, bc = (
        k["refund-request"],
        k["ledger"],
        k["transaction-event"],
        k["balance-check"],
    )
    cid = req["contract_id"]
    ct, sev = contracts[cid], settled_events[cid]
    r.check(
        "refund targets a settled contract by id, hash and settled-event hash",
        req["contract_hash"] == ct["hash"] and req["settled_event_hash"] == digest(sev),
    )
    window_end = dt.datetime.fromisoformat(sev["occurred_at"]) + dt.timedelta(
        hours=ct["body"]["terms"]["refund_window_hours"]
    )
    r.check(
        "request is inside the contract's refund window",
        dt.datetime.fromisoformat(req["requested_at"]) <= window_end
        and req["within_refund_window"],
    )
    first = min(sev["ledger_entry_ids"])
    p = ct["body"]["parties"]
    before = {
        a: sum(e["delta"] for e in ledger if e["acct"] == a and e["id"] < first)
        for a in (p["buyer"], p["seller"])
    }
    r.check(
        f"balances before the original trade re-derived {before}",
        before == req["balances_before_original_trade"],
    )
    r.check(
        "append-only: every earlier entry is still there, unchanged",
        lg["all_entries"][: len(ledger)] == ledger
        and lg["entries_before_refund"] == len(ledger),
    )
    orig = {
        e["acct"]: e["delta"]
        for e in ledger
        if e["txn"] == cid and e["kind"] == "payment"
    }
    new = {e["acct"]: e["delta"] for e in lg["new_entries"]}
    r.check(
        "refund entries are the exact opposite of the payment, same txn id",
        new == {a: -d for a, d in orig.items()}
        and all(e["txn"] == cid and e["kind"] == "refund" for e in lg["new_entries"])
        and lg["all_entries"][len(ledger) :] == lg["new_entries"],
    )
    ledger = [dict(e) for e in lg["all_entries"]]
    totals = {}
    for e in ledger:
        if e["txn"] == cid:
            totals[e["acct"]] = totals.get(e["acct"], 0) + e["delta"]
    bal = {}
    for e in ledger:
        bal[e["acct"]] = bal.get(e["acct"], 0) + e["delta"]
    r.check("refund entries sum to 0", sum(new.values()) == 0 == lg["new_entries_sum"])
    r.check(
        f"contract {cid} nets to 0 per account after refund {totals}",
        all(v == 0 for v in totals.values())
        and totals == lg["contract_account_totals"],
    )
    r.check(
        "all-account balances sum to 0 after refund",
        bal == lg["balances_all_accounts"] and sum(bal.values()) == 0,
    )
    try:
        jsonschema.validate(ev, e_schema)
        valid = True
    except jsonschema.ValidationError as err:
        valid = False
        print("      ", err.message)
    r.check("refund event validates against meshkit.transaction-event/v1", valid)
    r.check(
        "refund event platform auth tag verifies",
        hmac.compare_digest(
            tag(
                keys["platform"],
                {x: v for x, v in ev.items() if x != "platform_auth_tag"},
            ),
            ev["platform_auth_tag"],
        ),
    )
    r.check(
        "refund event points at contract, settled event and new entries",
        ev["event"] == "refunded"
        and ev["contract_id"] == cid
        and ev["contract_hash"] == ct["hash"]
        and ev.get("refund_of") == digest(sev)
        and ev["ledger_entry_ids"] == [e["id"] for e in lg["new_entries"]],
    )
    frm, ok = move(cid, "refunded")
    r.check(
        "state settled -> refunded",
        ok
        and frm == "settled"
        and ev["state_from"] == "settled"
        and ev["state_to"] == "refunded",
    )
    after = {a: bal.get(a, 0) for a in (p["buyer"], p["seller"])}
    line = f"seller {after[p['seller']]} == {before[p['seller']]}, user {after[p['buyer']]} == {before[p['buyer']]}"
    r.check(
        f"one-line check re-derived: {line}",
        after == before
        and bc["after"] == after
        and bc["before"] == before
        and bc["ok"],
    )
    print(f"      log line: {bc['line']}")
    r.check(
        "second refund of the same contract was refused",
        "illegal transition" in k["second-refund-attempt"]["result"]
        and ALLOWED["refunded"] == set(),
    )

    print(f"== {r.n - len(r.failed)}/{r.n} checks passed")
    if r.failed:
        print("VERIFY FAILED:", "; ".join(r.failed))
        return 1
    print("VERIFY OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
