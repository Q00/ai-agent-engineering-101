"""Refresh public sale benchmarks independently of campaigns and customer replies."""

import argparse
from contextlib import contextmanager
import json
import os
import sqlite3
import time

from rank_watch import RUNTIME, get
from shop.assortment import PUBLIC_TRADE_CACHE
from shop.competition import comparable_prices, update_trade_evidence
from shop.store import Store


SHOP = "seochanit"
REFRESH_SECONDS = 300
SEED = RUNTIME / "negotiation" / "competitive-ledger.json"


@contextmanager
def watcher_lock():
    with (RUNTIME / "retail-watch.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def refresh(store, fetch, cache, shop):
    now = int(time.time())
    directory = fetch("/api/shops")
    listing = next(row for row in directory["shops"] if row["name"] == shop)
    chain = fetch("/api/chain")
    rules = {key: chain.get(key) for key in ("from_round", "market_fee_bps", "network_fee_credits")}
    cache = update_trade_evidence(fetch, cache, own_shop=shop, now=now, page_budget=160)
    arrived = int(time.time())
    on_hand = {sku for sku, count in listing["stock"].items() if type(count) is int and count > 0}
    benchmarks = {}
    for sku in sorted(on_hand):
        comparisons = comparable_prices(cache["sales"], directory, shop, arrived, sku)
        if comparisons:
            benchmarks[sku] = {grade: row["median"] for grade, row in comparisons.items()}
    supply = [row for row in cache["supply"] if row["data"]["sku"] in on_hand]
    evidence = {"shop": shop, "benchmarks": benchmarks, "supply": supply, "chain": rules}
    store.observe("4", "public_retail_evidence", f"{shop}:{arrived}:{cache['cursor']}", arrived, arrived, evidence)
    print(json.dumps({"observed_at": arrived, "cursor": cache["cursor"], "benchmarks": benchmarks}), flush=True)
    return cache


def run(store, watch):
    try:
        cache = json.loads(SEED.read_text(encoding="utf-8")) if SEED.is_file() else {}
    except (OSError, ValueError):
        cache = {}
    while True:
        try:
            if get("/api/restock").get("round") != 4:
                print("Round 4 is no longer active", flush=True)
                return 0
            cache = refresh(store, get, cache, SHOP)
            cached = PUBLIC_TRADE_CACHE.with_suffix(".tmp")
            cached.write_text(json.dumps({"shop": SHOP, "observed_at": int(time.time()), "sales": cache["sales"]},
                                         ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            cached.replace(PUBLIC_TRADE_CACHE)
        except (OSError, ValueError, KeyError, StopIteration, sqlite3.OperationalError) as error:
            print(f"Retail benchmark refresh delayed ({type(error).__name__})", flush=True)
            if not watch:
                return 1
            time.sleep(30)
            continue
        if not watch:
            return 0
        time.sleep(REFRESH_SECONDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    store = Store(RUNTIME / "negotiation" / "state.sqlite3")
    if not store.path.exists() or not store.initialized():
        store.initialize()
    try:
        with watcher_lock():
            if args.watch:
                (RUNTIME / "retail-watch.pid").write_text(f"{os.getpid()}\n", encoding="ascii")
            return run(store, args.watch)
    except OSError:
        print("Retail benchmark watcher is already running or its lock is unavailable", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
