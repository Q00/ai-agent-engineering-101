"""Hourly read-only observations for the Round 4 rank model."""
import argparse
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import fcntl
import json
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "meta" / "rank_observation"
MARKET = "https://market.ourolabs.ai"
RPC = "https://rpc-testnet.maroo.io/"
OWN = "lee-sungsoo"
KST = timezone(timedelta(hours=9))
DAY = 86400
PAGE_SIZE = 500
HISTORY_SLOP = 600


def request(url, body=None):
    payload = json.dumps(body).encode() if body is not None else None
    req = Request(url, data=payload, headers={
        "User-Agent": "r4-rank-observation/1.0",
        "Content-Type": "application/json",
    })
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.endswith("\n"):
                yield json.loads(line)


def initial_state():
    return {"seq": 0, "aliases": {}, "addresses": {}, "stats": {}, "own_events": []}


def normalize(shop):
    return shop.rstrip("/")


def apply_events(state, events):
    for event in events:
        seq = event["seq"]
        if seq <= state["seq"]:
            continue
        if seq != state["seq"] + 1 and state["seq"]:
            raise ValueError(f"ledger sequence gap after {state['seq']}")
        state["seq"] = seq
        if event.get("round", 4) != 4:
            continue
        kind, data = event["kind"], event["data"]
        if kind == "join" and data.get("role") == "shop":
            name = data["name"]
            if data.get("url"):
                state["aliases"][normalize(data["url"])] = name
            state["addresses"][name] = data["pubkey"]
        if kind not in ("grant", "supply", "settle"):
            continue
        shop = normalize(data["shop"])
        stat = state["stats"].setdefault(shop, [0] * 7)
        timestamp = event["ts"]
        if kind == "grant":
            change = [data["credits"], 0, 0, 0, 0, 0, 0]
        elif kind == "supply":
            outlay = sum(data[key] for key in ("total", "storage", "fees"))
            change = [0, outlay, 1, 0, 0, 0, 0]
        elif "sealed" in data:
            change = [0, 0, 0, 1, 0, 0, 1]
        else:
            change = [0, 0, 0, 1, data["amount"], data["shop_fee"], 0]
        stat[:] = [a + b for a, b in zip(stat, change)]
        if state["aliases"].get(shop, shop) == OWN:
            own_event = {"ts": timestamp, "kind": kind, "change": change}
            if kind == "settle" and "sealed" in data:
                own_event["seal"] = {"seq": seq, "kind": kind, "data": data}
            state["own_events"].append(own_event)
    if state["own_events"]:
        cutoff = state["own_events"][-1]["ts"] - 30 * 3600
        state["own_events"] = [event for event in state["own_events"] if event["ts"] >= cutoff]


def sync_ledger(state):
    for _ in range(80):
        events = request(f"{MARKET}/api/ledger?after={state['seq']}")
        old_seq = state["seq"]
        apply_events(state, events)
        if len(events) < PAGE_SIZE:
            return
        if old_seq == state["seq"]:
            raise ValueError("ledger pagination did not advance")
        time.sleep(0.3)
    raise ValueError("ledger page limit reached before the head")


def cash_and_revenue(stats, balance=None):
    grant, buys, count, sales, public, fees, sealed = stats
    if not sealed:
        return public - fees - buys, public
    cash = balance - grant + 205 * count
    inferred = round((Decimal(cash + buys + 210 * sales) / Decimal("0.99")))
    return cash, max(public, inferred)


def standings(board, state, balances=None):
    names = {row["name"]: row["rank"] for row in board if type(row.get("rank")) is int}
    if OWN not in names:
        raise ValueError("own shop missing from ranked board")
    shops = {name: [0] * 7 for name in names}
    addresses = {}
    board_aliases = {}
    for row in board:
        name = row["name"]
        if name not in names:
            continue
        url = (row.get("card") or {}).get("url")
        if url:
            url = normalize(url)
            board_aliases[url] = name
            joined = state["aliases"].get(url)
            if joined in state["addresses"]:
                addresses[name] = state["addresses"][joined]
                board_aliases[joined] = name
        if name in state["addresses"]:
            addresses[name] = state["addresses"][name]
    for raw_shop, values in state["stats"].items():
        joined = state["aliases"].get(raw_shop, raw_shop)
        name = board_aliases.get(raw_shop, board_aliases.get(joined, joined))
        if name in shops:
            shops[name] = [a + b for a, b in zip(shops[name], values)]
    if not shops[OWN][0]:
        raise ValueError("own grant missing from ledger history")
    sealed = {name: addresses[name] for name, stats in shops.items() if stats[-1]}
    if balances is None:
        balances = chain_balances(sealed)
    return names, shops, {name: cash_and_revenue(stats, balances.get(name))
                          for name, stats in shops.items()}, balances


def chain_balances(addresses):
    if not addresses:
        return {}
    batch = [{"jsonrpc": "2.0", "method": "eth_getBalance", "id": i,
              "params": [address, "latest"]} for i, address in enumerate(addresses.values())]
    results = {row["id"]: row.get("result") for row in request(RPC, batch)}
    if not all(isinstance(results.get(i), str) for i in range(len(batch))):
        raise ValueError("incomplete sealed-shop balance batch")
    return {name: int(results[i], 16) // 10**15 for i, name in enumerate(addresses)}


def rank_model(values):
    # Twice the average rank position accounts for ties with integer arithmetic.
    def position(sorted_values, value):
        return bisect_left(sorted_values, value) + bisect_right(sorted_values, value) - 1

    def evaluate(extra):
        cash = {name: pair[0] + (extra if name == OWN else 0) for name, pair in values.items()}
        ordered_cash = sorted(cash.values())
        return {
            name: (3 * position(ordered_cash, cash[name]) + rank,
                   cash[name], values[name][1])
            for name, rank in revenue_positions.items()
        }

    revenue = sorted(pair[1] for pair in values.values())
    revenue_positions = {name: position(revenue, pair[1]) for name, pair in values.items()}

    def rank(extra):
        scores = evaluate(extra)
        return 1 + sum(score >= scores[OWN] for name, score in scores.items() if name != OWN)

    def required(target):
        lo, hi = 0, max(pair[0] for pair in values.values()) - values[OWN][0] + 1
        if rank(hi) > target:
            return None
        while lo < hi:
            mid = (lo + hi) // 2
            if rank(mid) <= target:
                hi = mid
            else:
                lo = mid + 1
        return lo

    cash, gross = values[OWN]
    above = sorted((pair[0] - cash, name) for name, pair in values.items() if pair[0] > cash)
    return {
        "model_rank": rank(0),
        "cash_rank": 1 + sum(pair[0] > cash for pair in values.values()),
        "sales_rank": 1 + sum(pair[1] > gross for pair in values.values()),
        "cash_to_8": required(8), "cash_to_6": required(6),
        "next_cash": list(above[0]) if above else None,
    }


def previous_cash(state, current, prior, balances_path):
    target = current - DAY
    if prior:
        nearest = min(prior, key=lambda row: abs(row["ts"] - target))
        if abs(nearest["ts"] - target) <= HISTORY_SLOP:
            return nearest["ts"], nearest["model_cash"]
    try:
        sample = min(
            (row for row in read_rows(balances_path) if abs(row["ts"] - target) <= HISTORY_SLOP
             and OWN in row["data"]),
            key=lambda row: abs(row["ts"] - target),
            default=None,
        )
    except FileNotFoundError:
        return None, None
    if sample is None:
        return None, None
    own_stats = own_at(state, sample["ts"])
    balance = int(sample["data"][OWN]["credits"])
    return sample["ts"], cash_and_revenue(own_stats, balance)[0]


def own_at(state, timestamp):
    stats = [0] * 7
    for shop, values in state["stats"].items():
        if state["aliases"].get(shop, shop) == OWN:
            stats = [a + b for a, b in zip(stats, values)]
    for event in state["own_events"]:
        if event["ts"] > timestamp:
            stats = [a - b for a, b in zip(stats, event["change"])]
    return stats


def trade_window(state, start, end, proof_dir):
    from agent.sealed_ledger import hydrate

    buys = sales = missing = 0
    for event in state["own_events"]:
        if not start <= event["ts"] < end:
            continue
        buys += event["change"][1]
        amount = event["change"][4]
        if "seal" in event:
            amount = hydrate(event["seal"], proof_dir)["data"].get("amount")
            missing += amount is None
        sales += amount or 0
    return {"buys": buys, "sales": sales, "unpriced_sales": missing}


def money(value, signed=False):
    if value is None:
        return "확인 중"
    sign = ("+" if value >= 0 else "−") if signed else ("−" if value < 0 else "")
    amount = abs(value)
    if amount >= 1_000_000:
        return f"{sign}{amount / 1_000_000:.2f}M"
    return f"{sign}{amount:,}"


def inventory_open(path, now):
    midnight = int(datetime.fromtimestamp(now, KST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    start = {}
    if path.exists():
        for row in read_rows(path):
            stamp = row.get("ts")
            if (type(stamp) in (int, float) and start.get("ts", 0) < stamp <= midnight
                    and type(row.get("inventory_cost")) in (int, float)):
                start = row
    return {
        "inventory_day": midnight,
        "inventory_open_at": start.get("ts"),
        "inventory_open_cost": start.get("inventory_cost"),
    }


def format_observation(report):
    r = report
    start, end = r.get("inventory_open_cost"), r["inventory_cost"]
    stock = f"{money(end)}(오늘 시작값 확인 중)"
    if start is not None and end is not None:
        stock = f"{money(start)}→{money(end)}(오늘 시작 대비 {money(end - start, True)})"
    date = datetime.fromtimestamp(r["ts"], KST).strftime("%H:%M")
    line = (f"보드 {r['board_rank']}위(모델 {r['model_rank']}위) · "
            f"8위까지 현금 {money(r['cash_to_8'], True)}(참고) · 재고 현금화 진행 원가 {stock} "
            f"· 24h 현금 {money(r['cash_delta_24h'], True)} · {date} KST")
    trade = r["trade_24h"]
    missing = f" 이상(봉인 금액 미확인 {trade['unpriced_sales']}건)" if trade["unpriced_sales"] else ""
    action = ("24h 매입 " + money(trade["buys"]) + ", 판매 " + money(trade["sales"]) + missing)
    return line, action


def latest_book(path):
    if not path.exists():
        return {}
    with path.open("rb") as stream:
        start = max(0, stream.seek(0, os.SEEK_END) - 256 * 1024)
        stream.seek(start)
        lines = stream.read().split(b"\n")
    for row in reversed(lines[1:-1] if start else lines[:-1]):
        if row:
            return json.loads(row)
    return {}


def save(path, contents):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(contents, ensure_ascii=False) + "\n", encoding="utf-8")
    pending.replace(path)


def observe(cache, root, now=None):
    cache.mkdir(parents=True, exist_ok=True)
    with (cache / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        now = int(time.time()) if now is None else now
        slot = now // 3600
        snapshot = cache / "latest.json"
        state_path = cache / "ledger.json"
        history_path = cache / "history.json"
        if datetime.fromtimestamp(now, KST).minute < 26:
            return
        history = json.loads(history_path.read_text()) if history_path.exists() else []
        if history and history[-1]["slot"] == slot:
            if not snapshot.exists() or json.loads(snapshot.read_text())["slot"] != slot:
                save(snapshot, history[-1])
            return
        state = json.loads(state_path.read_text())
        sync_ledger(state)
        save(state_path, state)
        board = request(MARKET + "/api/board")
        if board.get("round") != 4:
            raise ValueError("unexpected market round")
        ranks, stats, values, balances = standings(board["shops"], state)
        book_path = root / "agent/data/book.jsonl"
        book = latest_book(book_path)
        today = int(datetime.fromtimestamp(now, KST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        last = history[-1] if history else {}
        opened = ({key: last[key] for key in ("inventory_day", "inventory_open_at", "inventory_open_cost")}
                  if last.get("inventory_day") == today and last.get("inventory_open_cost") is not None
                  else inventory_open(book_path, now))
        baseline_ts, baseline = previous_cash(state, now, history, root.parent / "r4-rank/balances.jsonl")
        cash = values[OWN][0]
        proofs = root / "agent/data/archive/sealed"
        report = {
            **rank_model(values), **opened, "ts": now, "slot": slot, "ledger_seq": state["seq"],
            "board_rank": ranks[OWN], "model_cash": cash, "model_sales": values[OWN][1],
            "cash_baseline_at": baseline_ts, "cash_baseline": baseline,
            "cash_delta_24h": cash - baseline if baseline is not None else None,
            "inventory_cost": book.get("inventory_cost"), "book_at": book.get("ts"),
            "book_balance": book.get("balance"), "book_start": book.get("start"),
            "chain_balance": balances.get(OWN), "grant": stats[OWN][0], "supply_count": stats[OWN][2],
            "trade_24h": trade_window(state, now - DAY, now, proofs),
        }
        report["line"], report["action"] = format_observation(report)
        save(history_path, [row for row in history if row["ts"] >= now - 4 * DAY] + [report])
        save(snapshot, report)
        print(report["line"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, help="fold a complete cached public ledger without network")
    parser.add_argument("--cache", type=Path, default=CACHE)
    args = parser.parse_args()
    if args.seed:
        state = initial_state()
        apply_events(state, read_rows(args.seed))
        args.cache.mkdir(parents=True, exist_ok=True)
        path = args.cache / "ledger.json"
        with path.open("x", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=False)
        print(f"Seeded through seq {state['seq']}")
    else:
        observe(args.cache, ROOT)


if __name__ == "__main__":
    main()
