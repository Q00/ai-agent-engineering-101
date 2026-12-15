"""Run local SQLite checks against synthetic rows in a disposable database."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter


def check_database(path):
    with closing(sqlite3.connect(path)) as db:
        mode = db.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
        db.executescript("""
            CREATE TABLE reservations(unit_id TEXT PRIMARY KEY, request_id TEXT NOT NULL);
            CREATE TABLE events(source TEXT NOT NULL, round INTEGER NOT NULL, seq INTEGER NOT NULL,
                                PRIMARY KEY(source, round, seq));
            CREATE TABLE money(amount_wei TEXT NOT NULL);
            CREATE VIRTUAL TABLE aliases USING fts5(label, tokenize='trigram');
        """)
        with db:
            db.execute("INSERT INTO aliases VALUES (?)", ("김치찌개 간편식",))
            db.execute("INSERT INTO aliases VALUES (?)", ("저지방 우유",))
            db.execute("INSERT INTO money VALUES (?)", (str(300_000 * 10**15),))
        # A phrase preserves the intervening space as part of the trigram.
        found = db.execute("SELECT label FROM aliases WHERE aliases MATCH ?", ('"찌개 간편"',)).fetchone()
        assert found == ("김치찌개 간편식",), found
        assert db.execute("SELECT label FROM aliases WHERE aliases MATCH ?", ("우유",)).fetchone() is None
        assert int(db.execute("SELECT amount_wei FROM money").fetchone()[0]) == 300_000 * 10**15
        for _ in range(2):
            with db:
                db.execute("INSERT INTO events VALUES ('ledger', 4, 50) ON CONFLICT DO NOTHING")
        assert db.execute("SELECT count(*) FROM events").fetchone()[0] == 1
        db.execute("BEGIN IMMEDIATE")
        started = perf_counter()
        with closing(sqlite3.connect(path, timeout=0.08)) as other:
            try:
                other.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                assert exc.sqlite_errorcode == sqlite3.SQLITE_BUSY
            else:
                raise AssertionError("another writer entered while the write lock was held")
        lock_wait = perf_counter() - started
        db.rollback()

    count = 8
    start = Barrier(count)

    def compete(i):
        with closing(sqlite3.connect(path, timeout=2)) as writer:
            start.wait(timeout=5)
            with writer:
                return writer.execute(
                    "INSERT INTO reservations VALUES (?, ?) ON CONFLICT DO NOTHING",
                    ("one-stock-unit", f"synthetic-{i}"),
                ).rowcount

    with ThreadPoolExecutor(max_workers=count) as pool:
        wins = list(pool.map(compete, range(count)))
    assert sum(wins) == 1
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM reservations").fetchone()[0] == 1
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    return {
        "scope": "local synthetic SQLite checks, no kit or A2A load test",
        "python": sys.version.split()[0],
        "sqlite": sqlite3.sqlite_version,
        "journal_mode": mode,
        "reservation_attempts": count,
        "reservations_committed": sum(wins),
        "replayed_ledger_rows_retained": 1,
        "busy_timeout_configured_ms": 80,
        "measured_busy_wait_ms": round(lock_wait * 1000, 1),
        "fts5_trigram_match_and_short_query_limit": True,
        "wei_decimal_text_roundtrip": True,
        "integrity_check": "ok",
    }


if __name__ == "__main__":
    with TemporaryDirectory(prefix="runtime-primitive-fixture-", dir=Path(__file__).resolve().parent) as work:
        print(json.dumps(check_database(Path(work) / "example.db"), indent=2))
