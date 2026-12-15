"""Append-only settlement for one offline mini-app trade."""
import json
import os
import time
from pathlib import Path

from protocol import ACCOUNTS, digest, event, route_payment, settlement_deltas


class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.next_seq = 1
        self.previous = None
        self.failed = False
        with self.path.open("x", encoding="utf-8"):
            pass

    def append(self, *records):
        if self.failed:
            raise ValueError("journal write failed; preserve it and start a new run")
        lines = []
        seq, previous = self.next_seq, self.previous
        for kind, data in records:
            row = {"seq": seq, "previous": previous, "kind": kind, "data": data}
            previous = digest(row)
            lines.append(json.dumps({**row, "sha256": previous}, ensure_ascii=False, allow_nan=False))
            seq += 1
        try:
            with self.path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write("\n".join(lines) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            self.failed = True
            raise
        self.next_seq, self.previous = seq, previous


def balances(entries):
    return {account: sum(row["delta"] for row in entries if row["acct"] == account)
            for account in ACCOUNTS}


def entry_batch(entries, txn, deltas, phase):
    if set(deltas) != set(ACCOUNTS) or sum(deltas.values()) != 0:
        raise ValueError("unbalanced ledger batch")
    return entries + [
        {"txn": txn, "acct": account, "delta": deltas[account], "phase": phase}
        for account in ACCOUNTS
    ]


class Payment:
    def __init__(self, journal, mandate):
        self.journal = journal
        self.mandate = mandate
        self.entries = []
        self.state = "awaiting_agreement"
        self.wrapper = None
        self.trade_timestamp = None

    def begin(self, agreement, wrapper):
        if self.state != "awaiting_agreement":
            raise ValueError("payment already routed")
        decision = route_payment(wrapper, self.mandate)
        self.journal.append(
            ("agreement", agreement),
            ("contract", wrapper),
            ("routing", {"decision": decision, "mandate": self.mandate}),
        )
        self.wrapper = wrapper
        self.state = {"auto": "authorized", "confirm": "awaiting_confirmation", "reject": "rejected"}[decision]
        if decision == "auto":
            self.settle()
        return decision

    def confirm(self, answer, actor):
        if self.state != "awaiting_confirmation":
            raise ValueError("no payment waiting for confirmation")
        if type(answer) is not bool or actor != self.wrapper["body"]["parties"]["user"]:
            raise ValueError("invalid confirmation")
        self.journal.append(("confirmation", {"actor": actor, "approved": answer}))
        self.state = "authorized" if answer else "rejected"
        if answer:
            self.settle()

    def settle(self):
        if self.state != "authorized":
            raise ValueError("payment has not been authorized")
        body = self.wrapper["body"]
        amount = body["offer"]["total"]
        deltas = settlement_deltas(amount)
        entries = entry_batch(self.entries, body["contract_id"], deltas, "settlement")
        after = balances(entries)
        timestamp = int(time.time())
        self.journal.append(
            ("settlement_ledger", {"entries": entries, "balances": after, "sum": sum(after.values())}),
            ("settled", event(self.wrapper, "settled", amount, deltas["platform"], timestamp)),
        )
        self.entries, self.state, self.trade_timestamp = entries, "settled", timestamp

    def refund(self):
        if self.state != "settled":
            raise ValueError("the trade is not settled or has already been refunded")
        body = self.wrapper["body"]
        amount = body["offer"]["total"]
        before = balances([])
        original = balances(self.entries)
        reverse = {account: -original[account] for account in ACCOUNTS}
        entries = entry_batch(self.entries, body["contract_id"], reverse, "refund")
        after = balances(entries)
        if after != before:
            raise ValueError("refund did not restore opening balances")
        self.journal.append(
            ("refund_ledger", {"appended": entries[len(self.entries):], "balances": after,
                               "sum": sum(after.values())}),
            ("refunded", event(self.wrapper, "refunded", amount, original["platform"],
                               max(self.trade_timestamp, int(time.time())))),
            ("refund_check", {"before": before, "after": after, "state": "refunded",
                              "line": f"user {before['user']} == {after['user']}; "
                                      f"seller {before['seller']} == {after['seller']}"}),
        )
        self.entries, self.state = entries, "refunded"
