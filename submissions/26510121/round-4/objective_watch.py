"""Refresh and validate a Round 4 ranking surrogate, then notify the local operator."""

from argparse import ArgumentParser
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from rank_watch import RUNTIME, get, tail_seq
from shop.objective import update


STATE = RUNTIME / "objective-watch-state.json"
STATUS = RUNTIME.parent / "app" / "objective-status.json"
INTERVAL = 300
HOUR = 3600


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(data, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


@contextmanager
def worker_lock(path=None):
    with (path or RUNTIME / "objective-watch.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def number(row, key):
    value = row.get(key)
    return value if type(value) in {int, float} else 0


def cursor_page(cursor, end):
    while cursor < end:
        rows = get(f"/api/ledger?after={cursor}")
        if not rows or rows[0]["seq"] != cursor + 1:
            raise ValueError("objective ledger did not advance continuously")
        for row in rows:
            if row["seq"] > end:
                return
            if row["seq"] != cursor + 1:
                raise ValueError("objective ledger has a missing sequence")
            yield row
            cursor = row["seq"]


def apply_ledger(finance, rows):
    aliases, shops = finance["aliases"], finance["shops"]
    for row in rows:
        if row["round"] != 4:
            continue
        data, kind = row["data"], row["kind"]
        if kind == "join" and data.get("role") == "shop" and isinstance(data.get("url"), str):
            aliases[data["url"].rstrip("/")] = data["name"]
        if kind not in {"supply", "settle", "expire", "storage", "refund", "broken"}:
            continue
        party = str(data.get("shop") or "").rstrip("/")
        name = aliases.get(party, party)
        if not name:
            continue
        current = shops.setdefault(name, {"purchase": 0, "storage": 0, "expired": 0, "refund": 0, "sales": []})
        if kind == "supply":
            current["purchase"] += number(data, "total")
            current["storage"] += number(data, "storage") + number(data, "fees")
        elif kind == "settle":
            current["sales"].append(row["ts"])
        elif kind == "expire":
            current["expired"] += number(data, "cost")
        elif kind == "storage":
            current["storage"] += number(data, "fee")
        elif kind == "broken":
            current["refund"] += number(data, "refunded")
        else:
            current["refund"] += number(data, "amount")


def live_boards():
    for _ in range(3):
        first = tail_seq()
        legacy = get("/api/board?round=3")
        board = get("/api/board?round=4")
        last = tail_seq()
        if board.get("current") != 4:
            raise ValueError("Round 4 is not current")
        if legacy.get("round") != 3 or board.get("round") != 4 or board.get("ranks_only") is not True:
            raise ValueError("paired boards are unavailable")
        if first == last:
            return int(time.time()), last, legacy, board
    raise ValueError("market changed while both boards were read")


def collect_features(state, at, cursor, legacy, board, runtime=RUNTIME):
    finance = state.setdefault("finance", {"cursor": 0, "aliases": {}, "shops": {}})
    if not finance["cursor"]:
        cached = max(runtime.glob("score-capture-*.json"), default=None)
        if cached:
            snapshot = read_json(cached)
            rows = snapshot.get("ledger", [])
            if rows and snapshot.get("cursor") == rows[-1]["seq"] <= cursor:
                apply_ledger(finance, rows)
                finance["cursor"] = snapshot["cursor"]
    if finance["cursor"] > cursor:
        raise ValueError("objective ledger cursor regressed")
    apply_ledger(finance, cursor_page(finance["cursor"], cursor))
    finance["cursor"] = cursor
    for aggregate in finance["shops"].values():
        aggregate["sales"] = [t for t in aggregate["sales"] if t >= at - 12 * HOUR]

    legacy_rows = {row["name"]: row for row in legacy["shops"]}
    order, features, joined = [], {}, {}
    for row in sorted((s for s in board["shops"] if type(s.get("rank")) is int), key=lambda s: s["rank"]):
        name = row["name"]
        reported = legacy_rows.get(name, {})
        if any(type(reported.get(key)) not in {int, float} for key in ("profit", "book", "stock_cost")):
            continue
        cash, book, stock = (reported[key] for key in ("profit", "book", "stock_cost"))
        if not abs(cash + stock - book) < 1:
            raise ValueError("Round 3 book and its components disagree")
        observed = finance["shops"].get(name, {})
        spend, storage = number(observed, "purchase"), number(observed, "storage")
        # The market adds net sale receipts to Cash and subtracts procurement, charges and recorded refunds.
        receipts = max(0, cash + spend + storage + number(observed, "refund"))
        order.append(name)
        features[name] = {"cash": cash, "book": book, "stock_cost": stock, "receipts": receipts,
                          "storage": storage, "expiry_share": number(observed, "expired") / max(1, spend),
                          **{f"sales_{h}h": sum(at - h * HOUR <= t <= at for t in observed.get("sales", [])) for h in (4, 6, 8, 12)}}
        joined[name] = row.get("joined") or reported.get("joined") or 0
    if len(order) < 2:
        raise ValueError("too few shops have paired rank and financial data")
    return {"at": at, "cursor": cursor, "order": order, "features": features, "joined": joined}


def desktop_alert(alert):
    if os.name != "nt":
        return False
    env = os.environ.copy()
    env["MARKET_OBJECTIVE_ALERT_TEXT"] = (f"순위 순서 재현율 {alert['rate']:.1%}\n"
                                          f"새 순위표 {alert['checks']}개 · {alert['pairs']:,}쌍\n가게 운영실에서 상세 확인")
    command = (
        "Add-Type -AssemblyName System.Windows.Forms, System.Drawing; "
        "$icon = New-Object System.Windows.Forms.NotifyIcon; "
        "$icon.Icon = [System.Drawing.SystemIcons]::Information; $icon.Visible = $true; "
        "$icon.ShowBalloonTip(12000, 'Round 4 목적함수 검증 알림', $env:MARKET_OBJECTIVE_ALERT_TEXT, "
        "[System.Windows.Forms.ToolTipIcon]::Info); "
        "[System.Media.SystemSounds]::Exclamation.Play(); Start-Sleep -Seconds 13; $icon.Dispose()"
    )
    subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", command],
                     creationflags=subprocess.CREATE_NO_WINDOW, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def sample(state_path=STATE, status_path=STATUS, notify=desktop_alert):
    state = read_json(state_path)
    at, cursor, legacy, board = live_boards()
    frame = collect_features(state, at, cursor, legacy, board, state_path.parent)
    status = update(state, frame)
    atomic_json(state_path, state)
    atomic_json(status_path, status)
    if (alert := state.get("alert")) and not alert["desktop_requested"]:
        if notify(alert):
            alert["desktop_requested"] = True
            atomic_json(state_path, state)
            atomic_json(status_path, status)
    return status


def run(watch):
    while True:
        try:
            status = sample()
            status["at"] = datetime.fromtimestamp(status["observed_at"]).astimezone().isoformat(timespec="seconds")
            print(json.dumps(status, ensure_ascii=True), flush=True)
        except (OSError, ValueError, KeyError) as error:
            print(f"Objective check delayed ({type(error).__name__}): {error}", flush=True)
            if not watch:
                return 1
        if not watch:
            return 0
        time.sleep(INTERVAL)


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Refresh every five minutes")
    args = parser.parse_args(argv)
    RUNTIME.mkdir(exist_ok=True)
    with worker_lock():
        if args.watch:
            (RUNTIME / "objective-watch.pid").write_text(f"{os.getpid()}\n", encoding="ascii")
        return run(args.watch)


if __name__ == "__main__":
    raise SystemExit(main())
