"""Compare public ledger footprints against the current Round 4 rankings."""

from collections import Counter, defaultdict
from itertools import combinations
import json
import time

from rank_watch import get
from shop.ranking import board_snapshot


def ledger_until(end):
    seen = []
    cursor = 0
    while cursor < end:
        batch = get(f"/api/ledger?after={cursor}")
        if not batch or batch[0]["seq"] <= cursor:
            raise ValueError("ledger did not advance")
        seen.extend(row for row in batch if row["seq"] <= end and row["round"] == 4)
        cursor = batch[-1]["seq"]
    return seen


def compare(board, ledger):
    aliases = defaultdict(set)
    for key, row in board.shops.items():
        for value in (row.name, row.card):
            if value:
                aliases[value].add(key)
    for event in ledger:
        data = event["data"]
        name, url = data.get("name"), data.get("url")
        if event["kind"] == "join" and data.get("role") == "shop" and isinstance(url, str):
            aliases[url.rstrip("/")].update(aliases.get(name, set()))
    rows = {key: Counter() for key in board.shops}
    buyers = defaultdict(set)
    for event in ledger:
        kind, data = event["kind"], event["data"]
        name = data.get("shop")
        keys = aliases.get(name.rstrip("/"), ()) if isinstance(name, str) else ()
        if len(keys) != 1:
            continue
        key = next(iter(keys))
        counts = rows[key]
        if kind == "settle":
            counts["settled"] += 1
            price, fee, buyer = data.get("amount"), data.get("shop_fee"), data.get("buyer")
            if not data.get("sealed") and type(price) is int and price >= 0:
                counts["visible_amounts"] += 1
                counts["gross"] += price
                if type(fee) is int and 0 <= fee <= price:
                    counts["visible_receipts"] += 1
                    counts["sale_receipts"] += price - fee
            if not data.get("sealed") and isinstance(buyer, str) and buyer:
                counts["visible_buyers"] += 1
                buyers[key].add(buyer)
        elif kind == "supply":
            counts["units_in"] += int(data.get("qty") or 0)
            counts["supplies"] += 1
            counts["merchandise_cost"] += int(data.get("total") or 0)
            counts["supply_fees"] += int(data.get("storage") or 0) + int(data.get("fees") or 0)
        elif kind == "review":
            counts["reviews"] += 1
        elif kind in {"broken", "refund", "bankrupt"}:
            counts[kind] += 1
    metrics = ("settled", "buyers", "gross", "units_in", "supplies", "merchandise_cost", "reviews", "broken",
               "refund", "bankrupt", "sell_through", "cash_proxy")
    ranked = []
    for key, rank in sorted(board.shops.items(), key=lambda row: row[1].rank or 10**6):
        if rank.rank is not None or key == "@seochanit":
            counts = rows[key]
            counts["buyers"] = len(buyers[key]) if counts["visible_buyers"] == counts["settled"] else None
            counts["cash_proxy"] = (counts["sale_receipts"] - counts["merchandise_cost"] - counts["supply_fees"]
                                    if counts["visible_receipts"] == counts["settled"] else None)
            if counts["visible_amounts"] != counts["settled"]:
                counts["gross"] = None
            counts["sell_through"] = round(counts["settled"] / max(1, counts["units_in"]), 4)
            ranked.append({"shop": key, "rank": rank.rank, "visible_unique_buyers": len(buyers[key]),
                           "visible_sale_amounts": counts["visible_amounts"],
                           **{metric: counts[metric] for metric in metrics}})
    associations = {}
    for metric in metrics:
        pairs = [(higher, lower) for higher, lower in combinations(ranked, 2)
                 if higher["rank"] and lower["rank"] and higher["rank"] < lower["rank"]
                 and higher[metric] is not None and lower[metric] is not None and higher[metric] != lower[metric]]
        wins = sum(higher[metric] > lower[metric] for higher, lower in pairs)
        associations[metric] = {"higher_rank_has_more": wins, "non_tied_pairs": len(pairs)}
    return {"snapshot_at": board.at, "cursor": board.seq, "shop_count": len(board.shops),
            "ledger_round_events": len(ledger), "associations": associations, "ranked": ranked}


def main():
    payload = get("/api/board?round=4")
    tail = get("/api/ledger?after=-1")
    board = board_snapshot(payload, int(time.time()), tail[-1]["seq"] if tail else 0)
    if board is None:
        raise SystemExit("Round 4 ranks-only view unavailable")
    print(json.dumps(compare(board, ledger_until(board.seq)), ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
