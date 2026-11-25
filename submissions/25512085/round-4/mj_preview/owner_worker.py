"""Non-trading MJ public observer. One private writer; publish only a bounded, atomic aggregate.

Uses the hash-verifying collector supplied with MJ. It calls only public GET restock,
shops and ledger. No SDK, model, wallet, forum, owner cookie, customer data, or agent tools.
"""

import argparse
from contextlib import closing
import hashlib
import http.client
import importlib.util
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

from observation import _sample, _settlements, _shops


APP_ID = 0x4D4A4F31
ENDPOINTS = ("restock", "shops", "ledger")
NORM_HASH = "1c1df60b0d24b19502172ae7ecf92ca2267ce5c649cb4ba65bdc4ccebfc48063"
DAY = 86400


def upstream(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != NORM_HASH:
        raise ValueError("unexpected observer version")
    spec = importlib.util.spec_from_file_location("mj_public_collector", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def natural(n):
    return type(n) is int and 0 <= n <= 2**53-1


def stock_info(info, data):
    if data is None:
        return info
    if data.get("summary_version") != 1:
        return _shops(info, data)  # Also read the unmodified two-window validation DB.
    state = data.get("state")
    if state in ("invalid", "unconfirmed_round"):
        return {**info, "state": state}
    listed, reporting, own = (data.get(k) for k in ("listed", "reporting", "own_public_stock"))
    if state != "fresh" or not natural(listed) or not natural(reporting) or reporting > listed:
        return {**info, "state": "invalid"}
    if own is not None:
        if not isinstance(own, dict) or not all(natural(own.get(k)) for k in ("skus", "units")):
            return {**info, "state": "invalid"}
        own = {"skus": own["skus"], "units": own["units"]}
    return {**info, "listed": listed, "reporting": reporting, "own_public_stock": own}


def rest_info(info, data):
    if data is None:
        return info
    if type(data.get("round")) is not int or data["round"] != 4:
        return {**info, "state": "unconfirmed_round"}
    op, n, a, b = (data.get(k) for k in ("open", "now", "opens_at", "closes_at"))
    if (type(op) is not bool or not all(natural(x) for x in (n, a, b))
            or a >= b or op != (a <= n < b)):
        return {**info, "state": "invalid"}
    if abs(n-info["observed_at"]) > 30:
        return {**info, "state": "invalid_time"}
    return {**info, "open": op, "opens_at": a, "closes_at": b}


def snapshot(path, *, now=None):
    now = time.time() if now is None else now
    base = {"as_of": int(now), "round_filter": 4, "database": "unavailable"}
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            shops = stock_info(*_sample(db, "shops", now))
            ledger = _settlements(db, *_sample(db, "ledger", now))
            restock = rest_info(*_sample(db, "restock", now))
    except (sqlite3.Error, OSError, ValueError, TypeError, OverflowError):
        return base
    return {**base, "database": "read_only", "shops": shops, "ledger": ledger, "restock": restock}


def publish(target, data):
    # Only the aggregate ever exists in the static tree, including the temporary file.
    raw = (json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))+"\n").encode()
    if len(raw) > 4096 or target.name != "snapshot.json" or target.is_symlink():
        raise ValueError("invalid snapshot destination or size")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".mj-", suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def open_store(path):
    if path.is_symlink() or path.name != "owner.sqlite3":
        raise ValueError("unexpected database destination")
    create = not path.exists()
    if create:
        with path.open("xb"):
            pass
    db = sqlite3.connect(path, timeout=2)
    try:
        if create:
            db.executescript(f"""
                BEGIN;
                PRAGMA application_id={APP_ID};
                CREATE TABLE samples(id INTEGER PRIMARY KEY, utc REAL NOT NULL, endpoint TEXT NOT NULL,
                                     payload TEXT, error TEXT);
                CREATE INDEX samples_source ON samples(endpoint,id);
                CREATE TABLE ledger(seq INTEGER PRIMARY KEY, utc REAL NOT NULL, round INTEGER NOT NULL,
                                    kind TEXT NOT NULL, sealed INTEGER NOT NULL, hash TEXT NOT NULL);
                CREATE INDEX ledger_kind_time ON ledger(round,kind,utc);
                CREATE TABLE throttle(id INTEGER PRIMARY KEY, until_utc REAL NOT NULL);
                COMMIT;
            """)
        if db.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
            raise ValueError("refusing to modify a non-owner database")
        db.execute("PRAGMA max_page_count=16384")  # 64 MiB with the default 4 KiB page size.
        return db
    except BaseException:
        db.close()
        raise


class CompactLedger:
    """Let the pinned MJ implementation verify raw rows in memory; persist no identifiers or text."""
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql):
        if sql != "SELECT seq,hash FROM ledger ORDER BY seq DESC LIMIT 1":
            raise ValueError("unsupported ledger query")
        return self.conn.execute(sql)

    def executemany(self, sql, rows):
        if sql != "INSERT INTO ledger VALUES (?,?,?,?,?,?,?,?,?,?,?)":
            raise ValueError("unsupported ledger insert")
        compact = []
        for seq, utc, rnd, kind, _, _, _, _, sealed, chain_hash, _ in rows:
            if (not natural(seq) or not natural(rnd) or type(utc) not in (int, float)
                    or not math.isfinite(utc) or not isinstance(kind, str)):
                raise ValueError("invalid ledger metadata")
            compact.append((seq, utc, rnd, "settle" if kind == "settle" else "other", sealed, chain_hash))
        self.conn.executemany("INSERT INTO ledger VALUES (?,?,?,?,?,?)", compact)


def collect(db, observer, get, *, now=time.time):
    problems, rest, caught_up = [], None, False
    wait = db.execute("SELECT until_utc FROM throttle WHERE id=1").fetchone()
    if wait and wait[0] > now():
        return max(1, math.ceil(wait[0]-now())), ["throttled"]
    cooldown = 0
    with db:
        for name in ENDPOINTS:
            data, error = None, None
            if cooldown:
                error = "throttled"
            else:
                try:
                    if name == "ledger":
                        data = observer.save_ledger(CompactLedger(db), get, max_pages=3)
                        caught_up = data["current"]
                    elif name == "restock":
                        item = observer.snapshot(name, get("/api/restock"))
                        data = {k: item.get(k) for k in ("round", "open", "now", "opens_at", "closes_at")}
                        if rest_info({"observed_at": now(), "state": "fresh"}, data)["state"] == "fresh":
                            rest = data
                    else:
                        item = observer.snapshot(name, get("/api/shops"))
                        data = {"summary_version": 1, **_shops({"state": "fresh"}, item)}
                except observer.RateLimit as exc:
                    cooldown = exc.seconds
                    db.execute("INSERT OR REPLACE INTO throttle VALUES(1,?)", (now()+cooldown,))
                    error = "throttled"
                except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError, TypeError, OverflowError):
                    error = "upstream_failure"  # Never publish or log upstream error text.
            if error:
                problems.append(name)
            db.execute("INSERT INTO samples(utc,endpoint,payload,error) VALUES(?,?,?,?)",
                       (now(), name, json.dumps(data, allow_nan=False) if data is not None else None, error))
        # Prune only this dedicated DB. Keep the ledger tail for the next overlap check.
        db.execute("DELETE FROM samples WHERE utc<?", (now()-DAY,))
        db.execute("DELETE FROM ledger WHERE utc<? AND seq<(SELECT MAX(seq) FROM ledger)", (now()-2*DAY,))
    if cooldown:
        return cooldown, problems
    if problems:
        return 60, problems
    interval = 60 if caught_up else 10
    return observer.next_poll(rest, max(0, now()-rest["now"]) if rest else 0, interval), []


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True, type=Path)
    args = ap.parse_args()
    root = args.root.resolve()
    private, public = root / ".kit/mj_owner_service", root / "app/mj-observation"
    if (private.resolve() != private or public.resolve() != public or not private.is_dir()
            or not public.is_dir() or not (private / "release/MJ-market-observer.py").is_file()):
        ap.error("expected dedicated release and directories")
    os.umask(0o077)
    import fcntl as lock  # Linux production guard, not a dependency of the offline projector.
    with (private / "writer.lock").open("a+b") as guard:
        lock.flock(guard, lock.LOCK_EX | lock.LOCK_NB)
        mod = upstream(private / "release/MJ-market-observer.py")
        api = mod.PublicAPI()
        dbfile = private / "owner.sqlite3"
        with closing(open_store(dbfile)) as db:
            last = None
            while True:
                delay, errs = collect(db, mod, api.get)
                data = snapshot(dbfile)
                publish(public / "snapshot.json", data)
                state = (data["database"], *(data.get(k, {}).get("state") for k in ENDPOINTS), tuple(errs))
                if state != last:
                    print("MJ observer states (db/restock/shops/ledger/errors):", state, flush=True)
                    last = state
                time.sleep(max(1, delay))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("MJ observer stopped:", type(exc).__name__, file=sys.stderr, flush=True)
        sys.exit(1)
