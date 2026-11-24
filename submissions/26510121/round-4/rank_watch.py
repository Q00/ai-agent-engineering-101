"""Sample the public Round 4 scoreboard and ledger in a separate read-only loop."""

from argparse import ArgumentParser
from collections import deque
from dataclasses import asdict
import json
from pathlib import Path
import time
from urllib.request import urlopen

from shop.ranking import board_snapshot, isolated_change


MARKET = "https://market.ourolabs.ai"
RUNTIME = Path(__file__).resolve().parent / ".runtime"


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


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Keep taking one sample every 45 seconds")
    args = parser.parse_args()
    RUNTIME.mkdir(exist_ok=True)
    history = deque(maxlen=3)
    while True:
        try:
            current = sample()
            if current is not None:
                history.append(current)
                append("rank-snapshots.jsonl", asdict(current))
                own = current.shops.get("@seochanit") or current.shops.get("shop:seochanit")
                print(json.dumps({"at": current.at, "seq": current.seq, "shops": len(current.shops),
                                  "ranked": sum(row.rank is not None for row in current.shops.values()),
                                  "own_rank": own.rank if own else None}), flush=True)
                if len(history) == 3 and history[0].seq < history[1].seq == current.seq:
                    before, after, confirmed = history
                    events = get(f"/api/ledger?after={before.seq}")
                    if events and events[-1]["seq"] == confirmed.seq:
                        result = isolated_change(before, after, confirmed, events)
                        if result is not None:
                            append("rank-observations.jsonl", result)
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
