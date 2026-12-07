"""Standalone local Week 13 teaching miniapp. All balances are simulated."""

import argparse
from datetime import datetime, timezone
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import shutil
import time
from uuid import uuid4

from week13_payment import (
    CONTRACT_SCHEMA, PaymentLog, canonical, check, contract_body, replay,
)

SELLER = "seller-26512076"
BUYER = "demo-user"
# Public course-demo keys allow independent replay. Never use production keys.
PARTY_KEYS = {BUYER: b"week13-demo-buyer", SELLER: b"week13-demo-seller"}
BASE = Path(__file__).resolve().parent
MANDATE = json.loads((BASE / "mandate.json").read_text(encoding="utf-8"))


def record(path, action, **fields):
    row = {"time": datetime.now(timezone.utc).isoformat(), "action": action, **fields}
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")


def negotiate():
    """Run the two local agent rules: initial offers, counteroffer and acceptance."""
    sku, ceiling, seller_floor, ask = "G0026722f", 3300, 3200, 3500
    buyer_first = ceiling - 300
    counter = max(buyer_first, seller_floor)
    check(buyer_first < counter <= ceiling < ask, "Negotiation rules produced no agreement")
    offer = {"sku": sku, "name": "무타공 클립형 키친타월 걸이", "quantity": 1,
             "total": counter, "currency": "credits"}
    turns = [
        {"party": SELLER, "action": "ask", "amount": ask},
        {"party": BUYER, "action": "offer", "amount": buyer_first},
        {"party": SELLER, "action": "counter", "amount": counter},
        {"party": BUYER, "action": "accept", "amount": counter},
    ]
    return {"seller": SELLER, "user": BUYER, "buyer_ceiling": ceiling,
            "seller_floor": seller_floor, "turns": turns, "offer": offer}


def auth_tags(body):
    content = canonical(body)
    return {side: hmac.new(PARTY_KEYS[actor], content, hashlib.sha256).hexdigest()
            for side, actor in body["parties"].items()}


def make_contract(agreement):
    body = {"schema": CONTRACT_SCHEMA, "contract_id": str(uuid4()),
            "parties": {"user": agreement["user"], "seller": agreement["seller"]},
            "offer": agreement["offer"]}
    return {"body": body, "hash": hashlib.sha256(canonical(body)).hexdigest(),
            "auth_tags": auth_tags(body)}


def verify_contract(wrapper):
    body = contract_body(wrapper)
    check(body["parties"] == {"user": BUYER, "seller": SELLER}, "Unexpected demo parties")
    expected = auth_tags(body)
    return wrapper["auth_tags"].keys() == expected.keys() and all(
        hmac.compare_digest(wrapper["auth_tags"][role], tag) for role, tag in expected.items()
    )


def verify_submission(directory):
    sale = directory / "transaction.jsonl"
    refund = directory / "refund.jsonl"
    check(refund.read_bytes().startswith(sale.read_bytes()), "Original transaction bytes changed")
    first = [json.loads(line) for line in sale.read_text(encoding="utf-8").splitlines()]
    agreement, wrapper, routing = first[0]["agreement"], first[1]["wrapper"], first[2]
    check(agreement == negotiate(), "Recorded negotiation is inconsistent with the agent rules")
    check(verify_contract(wrapper), "Party authentication failed")
    check(routing["mandate"] == MANDATE, "Routing used a different mandate")
    check(len(first) == 6, "Submission 1 must end with the settlement event")
    print(replay(sale))
    print(replay(refund))
    print("PASS: party tags, demo negotiation, mandate, byte-identical settlement prefix")
    after = json.loads(refund.read_text(encoding="utf-8").splitlines()[-2])["balances"]
    print(f"refund check: seller {after['seller']} == 0; user {after['user']} == 0; sum {sum(after.values())} == 0")


class MiniApp(BaseHTTPRequestHandler):
    active = None
    run_dir = None
    started = None
    root = BASE / "logs"

    def send_data(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def reply(self, status, data):
        self.send_data(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        if self.path == "/":
            self.send_data(200, (BASE / "index.html").read_bytes(), "text/html; charset=utf-8")
        else:
            self.reply(404, {"error": "Unknown page"})

    def do_POST(self):
        if self.path not in ("/trade", "/refund"):
            self.reply(404, {"error": "Unknown operation"})
            return
        try:
            if self.path == "/trade":
                self.trade()
            else:
                self.refund()
        except (ValueError, OSError) as error:
            self.reply(409, {"error": str(error)})

    def trade(self):
        cls = type(self)
        check(cls.active is None or cls.active.refunded, "Refund the current transaction before starting another")
        cls.started = time.monotonic()
        agreement = negotiate()
        wrapper = make_contract(agreement)
        cls.run_dir = cls.root / wrapper["body"]["contract_id"]
        cls.run_dir.mkdir(parents=True)
        cls.active = PaymentLog(cls.run_dir / "transaction.jsonl")
        record(cls.run_dir / "recorder.jsonl", "human_requested_mock_trade", trigger="POST /trade")
        check(cls.active.settle(agreement, wrapper, MANDATE, verify_w11=verify_contract),
              "The demo mandate did not auto-approve")
        record(cls.run_dir / "recorder.jsonl", "settlement_verified",
               elapsed_seconds=round(time.monotonic() - cls.started, 3))
        self.reply(200, {"status": "settled", "agreement": agreement,
                         "contract": wrapper, "receipt": cls.active.settled,
                         "files": str(cls.run_dir)})

    def refund(self):
        cls = type(self)
        check(cls.active is not None and not cls.active.refunded, "A settled, unrefunded transaction is required")
        refund = cls.run_dir / "refund.jsonl"
        with cls.active.output.open("rb") as source, refund.open("xb") as copy:
            shutil.copyfileobj(source, copy)
        cls.active.output = refund
        record(cls.run_dir / "recorder.jsonl", "human_requested_mock_refund", trigger="POST /refund")
        cls.active.refund()
        verify_submission(cls.run_dir)
        record(cls.run_dir / "recorder.jsonl", "trade_and_refund_verified",
               elapsed_seconds=round(time.monotonic() - cls.started, 3))
        self.reply(200, {"status": "refunded", "check": "user = 0, seller = 0, platform = 0, sum = 0",
                         "files": str(cls.run_dir)})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=8813, type=int)
    parser.add_argument("--logs", type=Path, default=BASE / "logs")
    parser.add_argument("--verify", type=Path, metavar="RUN_DIRECTORY")
    args = parser.parse_args()
    if args.verify:
        verify_submission(args.verify)
        return
    MiniApp.root = args.logs.resolve()
    with HTTPServer(("127.0.0.1", args.port), MiniApp) as server:
        print(f"Week 13 mock miniapp: http://127.0.0.1:{args.port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
