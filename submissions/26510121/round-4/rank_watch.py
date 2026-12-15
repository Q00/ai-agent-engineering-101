"""Sample the public Round 4 scoreboard and reconcile signed sales and deliveries."""

from argparse import ArgumentParser
from collections import deque
from dataclasses import asdict
import json
from hashlib import sha256
from pathlib import Path
import sqlite3
import time
from urllib.request import urlopen

from shop.ranking import Board, ShopRank, board_snapshot, isolated_change, logged_own_action, own_ledger_actions, own_rank_delta
from shop.settlement import pending_sales, reconcile_stock_sales
from shop.store import Store
from shop.supply_payment import pending_deliveries, reconcile_deliveries


MARKET = "https://market.ourolabs.ai"
RUNTIME = Path(__file__).resolve().parent / ".runtime"
OWN_KEY = "@seochanit"


def get(path):
    with urlopen(MARKET + path, timeout=8) as response:
        return json.load(response)


def tail_seq():
    rows = get("/api/ledger?after=-1")
    return rows[-1]["seq"] if rows else 0


def sample():
    before = tail_seq()
    data = get("/api/board?round=4")
    after = tail_seq()
    return board_snapshot(data, int(time.time()), after) if before == after else None


def append(name, payload):
    with (RUNTIME / name).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(payload, ensure_ascii=True, separators=(",", ":")) + "\n")


def recent_rows(path, max_bytes=1_048_576):
    if not path.is_file():
        return []
    with path.open("rb") as source:
        length = source.seek(0, 2)
        start = max(0, length - max_bytes)
        source.seek(start)
        if start:
            source.readline()
        result = []
        for line in source:
            try:
                result.append((sha256(line.rstrip()).hexdigest()[:24], json.loads(line)))
            except (UnicodeDecodeError, ValueError):
                continue
    return result


def restore_boards(now):
    path = RUNTIME / "rank-snapshots.jsonl"
    return [Board(row["round"], row["at"], row["seq"], {key: ShopRank(**value) for key, value in row["shops"].items()})
            for _, row in recent_rows(path) if 0 <= now - row["at"] <= 1800]


def track_own_actions(boards, done):
    current = boards[-1]
    own_key = OWN_KEY if OWN_KEY in current.shops else "shop:seochanit"
    if own_key not in current.shops or len(boards) < 2:
        return
    low, high = boards[0].at, current.at
    own = current.shops[own_key]
    events = get(f"/api/ledger?after={boards[0].seq}")
    actions = own_ledger_actions(events, {own.name, own.card})
    for key, entry in recent_rows(RUNTIME.parent / "logs" / "react.jsonl"):
        action = logged_own_action(entry, f"shop:{key}")
        if action is not None and low < action.at <= high:
            actions.append(action)
    done.intersection_update(action.key for action in actions)
    for action in sorted(actions, key=lambda row: row.at):
        if action.key in done:
            continue
        observed = own_rank_delta(action, boards, events, own_key, actions)
        if observed is not None:
            append("own-rank-actions.jsonl", observed)
            done.add(action.key)


def check_settlements(store, cursor):
    if not store.path.is_file():
        return None
    shop = OWN_KEY.removeprefix("@")
    sales = pending_sales(store, shop)
    supplies = pending_deliveries(store, shop)
    sent = [row["iat"] for _, row in sales.values()] + [at for _, _, at in supplies.values()]
    if not sent:
        return None
    recent = get("/api/ledger?after=-500")
    if not recent:
        return cursor
    completed = reconcile_stock_sales(store, sales, recent)
    supplied = reconcile_deliveries(store, shop, supplies, recent)
    boundary, head = recent[0]["seq"] - 1, recent[-1]["seq"]
    if cursor is None:
        cursor = 0 if min(sent) <= recent[0]["ts"] else boundary
    # Process current payments immediately, even while an old checkout needs historical reconciliation.
    for _ in range(4):
        if cursor >= boundary:
            break
        page = get(f"/api/ledger?after={cursor}")
        if not page or page[0]["seq"] != cursor + 1:
            break
        historical = [row for row in page if row["seq"] <= boundary]
        completed += reconcile_stock_sales(store, sales, historical)
        supplied += reconcile_deliveries(store, shop, supplies, historical)
        cursor = historical[-1]["seq"]
    if completed or supplied:
        print(json.dumps({"ledger_cursor": head, "local_sales_reconciled": completed,
                          "local_supplies_reconciled": supplied}), flush=True)
    return head if cursor >= boundary else cursor


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Keep taking one sample every 45 seconds")
    args = parser.parse_args()
    RUNTIME.mkdir(exist_ok=True)
    history = deque(restore_boards(int(time.time())), maxlen=42)
    done = {row["id"] for _, row in recent_rows(RUNTIME / "own-rank-actions.jsonl")}
    store = Store(RUNTIME / "negotiation" / "state.sqlite3")
    settlement_cursor = None
    while True:
        try:
            settlement_cursor = check_settlements(store, settlement_cursor)
        except (OSError, ValueError, KeyError, sqlite3.OperationalError) as error:
            print(f"Market receipt check delayed ({type(error).__name__})", flush=True)
        try:
            current = sample()
            if current is not None:
                history.append(current)
                append("rank-snapshots.jsonl", asdict(current))
                own = current.shops.get("@seochanit") or current.shops.get("shop:seochanit")
                print(json.dumps({"at": current.at, "seq": current.seq, "shops": len(current.shops),
                                  "ranked": sum(row.rank is not None for row in current.shops.values()),
                                  "own_rank": own.rank if own else None}), flush=True)
                if len(history) >= 3 and history[-3].seq < history[-2].seq == current.seq:
                    before, after, confirmed = (history[index] for index in (-3, -2, -1))
                    events = get(f"/api/ledger?after={before.seq}")
                    if events and events[-1]["seq"] == confirmed.seq:
                        result = isolated_change(before, after, confirmed, events)
                        if result is not None:
                            append("rank-observations.jsonl", result)
                track_own_actions(history, done)
            elif not args.watch:
                print("No stable Round 4 snapshot yet", flush=True)
                return 1
        except (OSError, ValueError) as error:
            print(f"Public rank read failed ({type(error).__name__})", flush=True)
            if not args.watch:
                return 1
        if not args.watch:
            return 0
        time.sleep(45)


if __name__ == "__main__":
    raise SystemExit(main())
