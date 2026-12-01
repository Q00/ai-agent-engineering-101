"""Third-party verifier. Reads only logs/, source/, mandate.json, schemas/ and config/demo_keys.json.

It does not import miniapp/ or run.py: every rule (canonical JSON, hashes, HMAC tags, the EIP-191 checkout
signature, the market ledger hash, the Round 4 fee rule, routing, ledger, state machine) is re-implemented
here, so a TA can replay the trade without trusting the generator.

    uv run python verify.py                       # offline, against the snapshots in source/
    uv run python verify.py --online              # also re-fetch the ledger events and both txs and compare
    uv run python verify.py --e2e X --refund Y --source DIR   # any other copy (e.g. a tampered one)

Exit code 0 when every check passes, 1 otherwise.
"""

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import sys
from pathlib import Path

import jsonschema
from eth_account import Account
from eth_account.messages import encode_defunct

HERE = Path(__file__).resolve().parent
GENESIS = "0" * 64
KST = dt.timezone(dt.timedelta(hours=9))
ALLOWED = {
    None: {"created"},
    "created": {"pending", "cancelled"},
    "pending": {"settled", "cancelled"},
    "settled": {"refunded"},
    "refunded": set(),
    "cancelled": set(),
}
SOURCE_FILES = [
    "talk_turn.json",
    "react_shop_desk.json",
    "checkout.jwt",
    "ledger_events.json",
    "chain_info.json",
    "chain_txs.json",
]


def canonical(x) -> bytes:
    return json.dumps(
        x, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def digest(x) -> str:
    return hashlib.sha256(canonical(x)).hexdigest()


def tag(key: str, x) -> str:
    return hmac.new(key.encode("utf-8"), canonical(x), hashlib.sha256).hexdigest()


def market_event_hash(ev: dict) -> str:
    """The market ledger's own chain: sha256 of the event without 'hash', sorted keys, compact, raw UTF-8.

    Same canonical form as digest(); the Korean buyer name only matches without ASCII escapes.
    """
    return digest({k: v for k, v in ev.items() if k != "hash"})


def b64url(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def kst(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, KST).isoformat()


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

    def schema(self, name: str, obj, schema):
        try:
            jsonschema.validate(obj, schema)
            return self.check(name, True)
        except jsonschema.ValidationError as err:
            return self.check(name, False, err.message)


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


def fee_rule(price: int, bps: int, network: int) -> dict:
    m = price * bps // 10000
    half = network // 2
    return {
        "m": m,
        "shop_fee": m + half,
        "buyer_fee": m + half,
        "market_fee": 2 * m,
        "network_fee_half": half,
    }


def sums(entries, cid=None):
    out = {}
    for e in entries:
        if cid is None or e["txn"] == cid:
            out[e["acct"]] = out.get(e["acct"], 0) + e["delta"]
    return out


def check_source(r: Report, src_dir: Path, online: bool) -> dict:
    print("== source: the real Round 4 trade")
    jwt = (src_dir / "checkout.jwt").read_text(encoding="utf-8").strip()
    talk = json.loads((src_dir / "talk_turn.json").read_text(encoding="utf-8"))
    react = json.loads((src_dir / "react_shop_desk.json").read_text(encoding="utf-8"))
    events = {
        e["kind"]: e
        for e in json.loads(
            (src_dir / "ledger_events.json").read_text(encoding="utf-8")
        )
    }
    chain = json.loads((src_dir / "chain_info.json").read_text(encoding="utf-8"))
    txs = json.loads((src_dir / "chain_txs.json").read_text(encoding="utf-8"))
    join, order, settle = events["join"], events["order"], events["settle"]
    s = settle["data"]
    head, body, sig = jwt.split(".")
    payload = json.loads(b64url(body))
    jwt_sha = hashlib.sha256(jwt.encode()).digest()

    for name, ev in events.items():
        r.check(
            f"market ledger {name} event seq {ev['seq']} hash recomputes",
            market_event_hash(ev) == ev["hash"],
        )
    r.check(
        "settle follows its order in the market's chain (settle.prev = order.hash)",
        settle["prev"] == order["hash"] and order["data"]["order"] == s["order"],
    )
    r.check(
        "order and settle name the same buyer", order["data"]["buyer"] == s["buyer"]
    )
    r.check(
        "join event is lee-sungsoo at the URL the settle names",
        join["data"]["name"] == "lee-sungsoo" and join["data"]["url"] == s["shop"],
    )
    signer = Account.recover_message(
        encode_defunct(text=f"{head}.{body}"), signature=b64url(sig)
    )
    r.check(
        f"checkout EIP-191 signer {signer} = shop address from the join event",
        json.loads(b64url(head)).get("alg") == "EIP191"
        and signer.lower() == join["data"]["pubkey"].lower(),
    )
    r.check(
        "settle.checkout_hash = base64url(sha256(checkout JWT))",
        base64.urlsafe_b64encode(jwt_sha).decode().rstrip("=") == s["checkout_hash"],
    )
    r.check(
        "checkout and settle agree on SKU, unit, price, grade claim, warranty",
        payload["item"] == s["sku"] == s["item"]
        and payload["unit"] == s["unit"]
        and payload["price"] == s["amount"]
        and payload["claim"] == s["claim"]
        and payload["warranty_hours"] == s["warranty_hours"]
        and payload["shop"] == "lee-sungsoo",
    )
    fees = fee_rule(
        payload["price"], chain["market_fee_bps"], chain["network_fee_credits"]
    )
    r.check(
        f"settle fees follow ROUND4.md (shop {fees['shop_fee']}, buyer {fees['buyer_fee']}, market {fees['market_fee']})",
        (s["shop_fee"], s["buyer_fee"], s["market_fee"])
        == (fees["shop_fee"], fees["buyer_fee"], fees["market_fee"]),
    )
    t, f = txs["tx_hash"], txs["fee_tx_hash"]
    wei = chain["credit_wei"]
    r.check(
        "both transfers succeeded on chain (receipt status 0x1)",
        t["receipt"]["status"] == "0x1" == f["receipt"]["status"],
    )
    r.check(
        "tx hashes are the ones the settle event names",
        t["tx"]["hash"] == s["tx_hash"] and f["tx"]["hash"] == s["fee_tx_hash"],
    )
    r.check(
        "both transfers come from the same buyer wallet",
        t["tx"]["from"] == f["tx"]["from"],
    )
    r.check(
        "price transfer goes to the shop wallet for P - shop_fee",
        t["tx"]["to"].lower() == join["data"]["pubkey"].lower()
        and int(t["tx"]["value"], 16) == (payload["price"] - fees["shop_fee"]) * wei,
    )
    r.check(
        "fee transfer goes to the market address for 2m",
        f["tx"]["to"].lower() == chain["market_address"].lower()
        and int(f["tx"]["value"], 16) == fees["market_fee"] * wei,
    )
    r.check(
        "both transfers carry sha256(checkout JWT) as data",
        t["tx"]["input"] == f["tx"]["input"] == "0x" + jwt_sha.hex(),
    )
    r.check(
        "conversation: same customer, reply quotes the checkout's price, within 60 s of signing",
        talk["from"] == s["buyer"]
        and str(payload["price"]) in talk["reply"]
        and abs(talk["ts"] - payload["iat"]) < 60,
    )
    obs_jwt = json.loads(react["observation"])["result"]["data"]["checkout_jwt"]
    r.check("shop_desk observation in react.jsonl holds this exact JWT", obs_jwt == jwt)
    if react["args"].get("claimed_from") != talk["from"]:
        print(
            f"      NOTE react.jsonl args name {react['args'].get('claimed_from')} for this shop_desk call; talk.jsonl and the market ledger name {talk['from']}"
        )

    if online:
        import httpx

        print("== online re-fetch")
        for ev in events.values():
            live = httpx.get(
                "https://market.ourolabs.ai/api/ledger",
                params={"after": ev["seq"] - 1},
                timeout=30,
            ).json()
            r.check(
                f"live ledger seq {ev['seq']} equals the snapshot",
                live and live[0] == ev,
            )
        for name, snap in txs.items():
            res = {}
            for m in ("eth_getTransactionByHash", "eth_getTransactionReceipt"):
                res[m] = httpx.post(
                    "https://rpc-testnet.maroo.io",
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": m,
                        "params": [snap["tx"]["hash"]],
                    },
                    timeout=30,
                ).json()["result"]
            same = all(
                res["eth_getTransactionByHash"][k] == v for k, v in snap["tx"].items()
            ) and all(
                res["eth_getTransactionReceipt"][k] == v
                for k, v in snap["receipt"].items()
            )
            r.check(f"live RPC {name} equals the snapshot", same)
    return {
        "jwt": jwt,
        "payload": payload,
        "talk": talk,
        "join": join,
        "order": order,
        "settle": settle,
        "chain": chain,
        "fees": fees,
        "src_dir": src_dir,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--e2e", default=str(HERE / "logs" / "e2e.jsonl"))
    ap.add_argument("--refund", default=str(HERE / "logs" / "refund.jsonl"))
    ap.add_argument("--source", default=str(HERE / "source"))
    ap.add_argument("--mandate", default=str(HERE / "mandate.json"))
    ap.add_argument("--keys", default=str(HERE / "config" / "demo_keys.json"))
    ap.add_argument(
        "--online",
        action="store_true",
        help="re-fetch the ledger events and both txs and compare to source/",
    )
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
    src = check_source(r, Path(args.source), args.online)

    # -- the submission's own record --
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

    print("== run meta")
    meta = e2e[0]["payload"]
    r.check("first record is run-meta", e2e[0]["kind"] == "run-meta")
    file_hashes = {
        f"source/{f}": hashlib.sha256((src["src_dir"] / f).read_bytes()).hexdigest()
        for f in SOURCE_FILES
    }
    r.check(
        "source/ files are the ones the run used",
        meta.get("source_files") == file_hashes,
    )
    r.check(
        "mandate.json hash matches the run", meta.get("mandate_hash") == digest(mandate)
    )
    r.check(
        "schema hashes match the run",
        meta.get("contract_schema_hash") == digest(c_schema)
        and meta.get("event_schema_hash") == digest(e_schema),
    )
    r.check(
        "demo key file hash matches the run", meta.get("demo_keys_hash") == digest(keys)
    )
    print(
        f"      randomness: {meta.get('randomness')}, llm calls: {meta.get('llm_calls')}"
    )

    recs = [x for x in e2e if x["step"].startswith("T1")]
    kinds = [x["kind"] for x in recs]
    steps = [int(x["step"].split(".")[1]) for x in recs]
    print("== trade T1")
    r.check(
        "steps 1->5 appear in order",
        steps == sorted(steps) and sorted(set(steps)) == [1, 2, 3, 4, 5],
        str(steps),
    )
    one = lambda k: [x["payload"] for x in recs if x["kind"] == k][0]  # noqa: E731
    ag, ct, rt, lg, ev = (
        one("negotiation-agreement"),
        one("transaction-contract"),
        one("routing"),
        one("ledger"),
        one("transaction-event"),
    )
    co, settle, fees = src["payload"], src["settle"], src["fees"]

    # (1) agreement = real conversation + signed checkout
    r.check(
        "(1) agreement_hash recomputes",
        digest({k: v for k, v in ag.items() if k != "agreement_hash"})
        == ag["agreement_hash"],
    )
    r.check(
        "(1) agreement carries the source checkout JWT and its decoded payload",
        ag["checkout_jwt"] == src["jwt"] and ag["checkout_payload"] == co,
    )
    r.check(
        "(1) agreement carries the source conversation turn",
        ag["conversation"][0]["text"] == src["talk"]["text"]
        and ag["conversation"][1]["text"] == src["talk"]["reply"]
        and ag["buyer"] == src["talk"]["from"],
    )
    r.check(
        "(1) recorded signature result matches the re-check",
        ag["signature"]["valid"] is True
        and ag["signature"]["recovered_signer"].lower()
        == src["join"]["data"]["pubkey"].lower(),
    )
    r.check(
        "(1) agreed total = checkout price",
        ag["agreed_total"] == ag["agreed_unit_price"] == co["price"],
    )

    # (2) contract wrapper
    b = ct["body"]
    cid = b["contract_id"]
    r.schema(
        "(2) wrapper validates against meshkit.transaction-contract/v1", ct, c_schema
    )
    r.check("(2) contract hash = sha256(canonical(body))", digest(b) == ct["hash"])
    r.check(
        "(2) buyer and seller demo auth tags verify",
        hmac.compare_digest(tag(keys["buyer"], b), ct["auth_tags"]["buyer"])
        and hmac.compare_digest(tag(keys["seller"], b), ct["auth_tags"]["seller"]),
    )
    r.check(
        "(2) contract amount and SKU match the signed checkout",
        b["offer"]["total"] == co["price"]
        and b["item"]["sku"] == co["item"]
        and b["item"]["unit"] == co["unit"]
        and b["item"]["grade"] == co["claim"],
    )
    r.check(
        "(2) contract amount and SKU match the ledger settle event",
        b["offer"]["total"] == settle["data"]["amount"]
        and b["item"]["sku"] == settle["data"]["sku"]
        and b["item"]["name"] == settle["data"]["name"],
    )
    r.check(
        "(2) contract terms match the checkout and /api/chain",
        b["terms"]
        == {
            "warranty_hours": co["warranty_hours"],
            "market_fee_bps": src["chain"]["market_fee_bps"],
            "network_fee_credits": src["chain"]["network_fee_credits"],
        },
    )
    r.check(
        "(2) contract points at the agreement and the checkout",
        cid == "ctr-" + ag["agreement_hash"][:16]
        and b["agreement"]
        == {
            "agreement_hash": ag["agreement_hash"],
            "checkout_id": co["id"],
            "checkout_hash": settle["data"]["checkout_hash"],
        }
        and b["parties"]["buyer"] == settle["data"]["buyer"]
        and b["parties"]["seller"] == co["shop"],
    )
    r.check(
        "(2) contract refers to this mandate",
        b["mandate_ref"]
        == {"mandate_id": mandate["mandate_id"], "mandate_hash": digest(mandate)},
    )

    # (3) routing
    decision, checks = route(ct, mandate, 0, rt["evaluated_at"])
    r.check(
        f"(3) routing re-derived from mandate.json: {decision}",
        decision == rt["decision"] and checks == rt["checks"],
        f"log says {rt['decision']}",
    )
    r.check(
        "(3) routing evaluated at the market's order time",
        rt["evaluated_at"] == kst(src["order"]["ts"]),
    )
    confirms = [x["payload"] for x in recs if x["kind"] == "human-confirm"]
    if decision == "confirm":
        r.check(
            "(3) confirm route has a y before pending",
            len(confirms) == 1 and confirms[0]["answer"] == "y",
        )
        print(f"      confirm channel: {confirms[0]['channel'] if confirms else None}")
    else:
        r.check("(3) auto route has no human-confirm record", not confirms)
    over = json.loads(json.dumps(ct))
    over["body"]["offer"]["total"] = mandate["auto_limit"] + 1
    r.check(
        "(3) mandate sanity: the same contract over auto_limit would route to confirm",
        route(over, mandate, 0, rt["evaluated_at"])[0] == "confirm",
    )
    state = {}
    trans_ok = True
    for x in recs:
        if x["kind"] == "state":
            frm = state.get(x["payload"]["contract_id"])
            trans_ok &= (
                x["payload"]["to"] in ALLOWED[frm] and frm == x["payload"]["from"]
            )
            state[cid] = x["payload"]["to"]
    r.check(
        "state created -> pending is legal and in order",
        trans_ok and state.get(cid) == "pending",
    )

    # (4) ledger
    p = b["parties"]
    seller_credit = co["price"] - fees["shop_fee"]
    want = {
        p["buyer"]: -(seller_credit + fees["market_fee"]),
        p["seller"]: seller_credit,
        p["platform"]: fees["market_fee"],
    }
    got = {e["acct"]: e["delta"] for e in lg["new_entries"]}
    r.check(
        f"(4) entries follow the Round 4 fee rule {want}",
        got == want
        and all(e["txn"] == cid and e["kind"] == "payment" for e in lg["new_entries"]),
    )
    r.check(
        "(4) seller and platform entries equal the two on-chain transfers",
        got[p["seller"]] * src["chain"]["credit_wei"]
        == int(
            json.loads((src["src_dir"] / "chain_txs.json").read_text())["tx_hash"][
                "tx"
            ]["value"],
            16,
        )
        and got[p["platform"]] == settle["data"]["market_fee"],
    )
    r.check("(4) new entries sum to 0", sum(got.values()) == 0 == lg["new_entries_sum"])
    r.check(
        "(4) ledger holds exactly these entries", lg["all_entries"] == lg["new_entries"]
    )
    ledger = [dict(e) for e in lg["all_entries"]]
    r.check(
        "(4) three contract accounts re-derived and sum to 0",
        sums(ledger, cid) == lg["contract_account_totals"]
        and sum(sums(ledger, cid).values()) == 0,
    )
    r.check(
        "(4) all-account balances re-derived and sum to 0",
        sums(ledger) == lg["balances_all_accounts"] and sum(sums(ledger).values()) == 0,
    )

    # (5) event
    r.schema("(5) event validates against meshkit.transaction-event/v1", ev, e_schema)
    r.check(
        "(5) platform auth tag verifies",
        hmac.compare_digest(
            tag(
                keys["platform"],
                {k: v for k, v in ev.items() if k != "platform_auth_tag"},
            ),
            ev["platform_auth_tag"],
        ),
    )
    r.check(
        "(5) event points at this contract id and hash, amounts and entries",
        ev["event"] == "settled"
        and ev["contract_id"] == cid
        and ev["contract_hash"] == ct["hash"]
        and ev["amount"] == co["price"]
        and ev["fee"] == fees["market_fee"]
        and ev["fee_breakdown"] == fees
        and ev["ledger_entry_ids"] == [e["id"] for e in lg["new_entries"]]
        and ev["mock"] is False,
    )
    x = ev["external_evidence"]
    s = settle["data"]
    r.check(
        f"(5) external evidence = market ledger seq {settle['seq']} and its tx hashes",
        x["ledger_seq"] == settle["seq"]
        and x["ledger_event_hash"] == settle["hash"]
        and x["order_seq"] == src["order"]["seq"]
        and x["checkout_hash"] == s["checkout_hash"]
        and x["tx_hash"] == s["tx_hash"]
        and x["fee_tx_hash"] == s["fee_tx_hash"],
    )
    r.check(
        "(5) event time = the market's settle time",
        ev["occurred_at"] == kst(settle["ts"]),
    )
    r.check(
        "(5) state pending -> settled",
        state.get(cid) == "pending"
        and ev["state_from"] == "pending"
        and ev["state_to"] == "settled",
    )
    state[cid] = "settled"
    r.check(
        "e2e summary states match the replay",
        e2e[-1]["kind"] == "summary" and e2e[-1]["payload"]["states"] == state,
    )

    # -- refund (mock) --
    print("== refund (mock)")
    k = {y["kind"]: y["payload"] for y in rf}
    r.check(
        "refund log order: request, ledger, event, balance-check, second attempt",
        [y["kind"] for y in rf]
        == [
            "refund-request",
            "ledger",
            "transaction-event",
            "balance-check",
            "second-refund-attempt",
        ],
    )
    req, rlg, rev, bc = (
        k["refund-request"],
        k["ledger"],
        k["transaction-event"],
        k["balance-check"],
    )
    r.check(
        "refund is marked mock in the request and the event",
        req.get("mock") is True and rev.get("mock") is True,
    )
    r.check(
        "refund targets the settled contract by id, hash and settled-event hash",
        req["contract_id"] == cid
        and req["contract_hash"] == ct["hash"]
        and req["settled_event_hash"] == digest(ev),
    )
    req_ts = dt.datetime.fromisoformat(req["requested_at"]).timestamp()
    r.check(
        "request is inside the checkout's warranty window",
        req_ts <= settle["ts"] + co["warranty_hours"] * 3600 and req["within_warranty"],
    )
    first = min(ev["ledger_entry_ids"])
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
        rlg["all_entries"][: len(ledger)] == ledger
        and rlg["entries_before_refund"] == len(ledger),
    )
    orig = {
        e["acct"]: e["delta"]
        for e in ledger
        if e["txn"] == cid and e["kind"] == "payment"
    }
    new = {e["acct"]: e["delta"] for e in rlg["new_entries"]}
    r.check(
        "refund entries are the exact opposite of the payment, same txn id",
        new == {a: -d for a, d in orig.items()}
        and all(e["txn"] == cid and e["kind"] == "refund" for e in rlg["new_entries"])
        and rlg["all_entries"][len(ledger) :] == rlg["new_entries"],
    )
    ledger = [dict(e) for e in rlg["all_entries"]]
    r.check("refund entries sum to 0", sum(new.values()) == 0 == rlg["new_entries_sum"])
    r.check(
        f"contract {cid} nets to 0 per account after refund",
        all(v == 0 for v in sums(ledger, cid).values())
        and sums(ledger, cid) == rlg["contract_account_totals"],
    )
    r.check(
        "all-account balances sum to 0 after refund",
        sums(ledger) == rlg["balances_all_accounts"]
        and sum(sums(ledger).values()) == 0,
    )
    r.schema(
        "refund event validates against meshkit.transaction-event/v1", rev, e_schema
    )
    r.check(
        "refund event platform auth tag verifies",
        hmac.compare_digest(
            tag(
                keys["platform"],
                {y: v for y, v in rev.items() if y != "platform_auth_tag"},
            ),
            rev["platform_auth_tag"],
        ),
    )
    r.check(
        "refund event points at contract, settled event and new entries",
        rev["event"] == "refunded"
        and rev["contract_id"] == cid
        and rev["contract_hash"] == ct["hash"]
        and rev.get("refund_of") == digest(ev)
        and rev["ledger_entry_ids"] == [e["id"] for e in rlg["new_entries"]],
    )
    r.check(
        "state settled -> refunded",
        "refunded" in ALLOWED[state[cid]]
        and rev["state_from"] == "settled"
        and rev["state_to"] == "refunded",
    )
    after = {a: sums(ledger).get(a, 0) for a in (p["buyer"], p["seller"])}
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
