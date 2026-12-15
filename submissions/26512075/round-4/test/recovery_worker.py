"""Offline recovery worker. Run in a child process with cwd=tempdir."""
import os
import sqlite3
import sys
from uuid import uuid4

from local_market import payment_amounts, settle


def crash_if(actual, requested):
    if actual == requested:
        os._exit(86)  # Simulate abrupt loss of the whole agent.


def run(fault, order_id):
    journal = sqlite3.connect("agent.db")
    market = sqlite3.connect("market.db")
    journal.executescript("""
        CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, state TEXT);
        CREATE TABLE IF NOT EXISTS intent (order_id TEXT, leg TEXT, hash TEXT,
                                           PRIMARY KEY (order_id, leg));
    """)
    with journal:
        journal.execute("INSERT OR IGNORE INTO orders VALUES (?, 'open')", (order_id,))

    # Assumed mock market capability: look up a settled order by its stable ID.
    settled = market.execute("SELECT 1 FROM settlements WHERE order_id=?", (order_id,)).fetchone()
    if not settled:
        price, route = market.execute("SELECT price, route FROM checkout WHERE order_id=?",
                                      (order_id,)).fetchone()
        hashes = {}
        payments = payment_amounts(price) if route == "agent" else {}
        for leg, amount in payments.items():
            key = (order_id, leg)
            intent = journal.execute("SELECT hash FROM intent WHERE order_id=? AND leg=?", key).fetchone()
            if intent:
                if intent[0] is None:
                    with journal:
                        journal.execute("UPDATE orders SET state='needs_review' WHERE id=?", (order_id,))
                    return 0
                hashes[leg] = intent[0]
                continue

            with journal:
                journal.execute("INSERT INTO intent VALUES (?, ?, NULL)", key)
            # Every call debits the wallet, including duplicate calls for the same leg.
            tx_hash = uuid4().hex
            with market:
                market.execute("INSERT INTO transfers VALUES (?, ?, ?, ?)", (tx_hash, *key, amount))
                market.execute("UPDATE balances SET wallet=wallet-?", (amount,))
            crash_if(f"{leg}_before_hash", fault)
            with journal:
                journal.execute("UPDATE intent SET hash=? WHERE order_id=? AND leg=?", (tx_hash, *key))
            hashes[leg] = tx_hash
            crash_if(f"{leg}_after_hash", fault)

        if fault == "503_before_commit":
            return 75
        settle(market, order_id, hashes)
        crash_if("settled_before_reply", fault)

    with journal:
        journal.execute("UPDATE orders SET state='complete' WHERE id=?", (order_id,))
    return 0


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
