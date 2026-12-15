"""Append state/action observations and later outcomes derived from the kit's logs."""
from bisect import bisect_right
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from harness import metrics


FILE = "agent/data/harness_episodes.jsonl"
HORIZON = 52 * metrics.HOUR


def append(root, events, existing):
    file = root / FILE
    fresh = [event for event in events if (event["kind"], event["id"]) not in existing]
    if fresh:
        with file.open("a", encoding="utf-8") as stream:
            for row in fresh:
                stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    return len(fresh)


def collect(root, data, now):
    observed = list(metrics.rows(root / FILE))
    existing = {(r.get("kind"), r.get("id")) for r in observed}
    opening = sorted({r.get("opens_at") for r in data["look"] if type(r.get("opens_at")) is int})
    look_samples = sorted([r for r in data["look"] if type(r.get("stock_units")) is int],
                          key=lambda row: row["ts"])
    books = data["book"]
    book_times = [r["ts"] for r in books]
    look_times = [r["ts"] for r in look_samples]
    counts = Counter()
    previous = None
    events = []
    for row in data["react"]:
        ts = row.get("ts", 0)
        tool = row.get("action")
        if not tool or not now - HORIZON <= ts <= now:
            continue
        payload = {key: value for key, value in row.items() if not key.startswith("_")}
        digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]
        counts[digest] += 1
        key = f"{digest}-{counts[digest]}"
        supply_i = bisect_right(opening, ts) - 1
        open_now = supply_i >= 0 and ts < opening[supply_i] + 90
        closed_known = supply_i + 1 < len(opening) or supply_i >= 0 and ts - opening[supply_i] < 1800
        supply = "창 열림" if open_now else "창 닫힘" if closed_known else "창 미확인"
        bi = bisect_right(book_times, ts) - 1
        li = bisect_right(look_times, ts) - 1
        count, stock_ts = None, None
        if bi >= 0 and isinstance(books[bi].get("units"), int):
            count, stock_ts = books[bi]["units"], book_times[bi]
        if li >= 0 and (stock_ts is None or look_times[li] >= stock_ts):
            count, stock_ts = look_samples[li]["stock_units"], look_times[li]
        state = supply + "·" + ("재고 30 미만" if count is not None and count < 30 else
                              "재고 30 이상" if count is not None else "재고 미확인")
        args = row.get("args") or {}
        step = {"kind": "step", "id": key, "ts": ts, "state": state, "stock_units": count,
                "stock_as_of": stock_ts, "previous": previous, "action": tool,
                "args": {k: args[k] for k in ("mode", "sku", "grade") if k in args},
                "reported_failure": metrics.failure(metrics.observation(row))}
        row["_episode"] = step
        events.append(step)
        previous = None if tool == "sleep" else tool
    append(root, events, existing)
    return existing


def outcomes(root, measured, now):
    rows = [{"kind": "outcome", "id": key, "seen_at": now, **value} for key, value in measured.items() if value]
    # Permit a second event when the slower 24h sale/margin fills a prior 1h result.
    previous = {r["id"]: {k: value for k, value in r.items() if k not in ("kind", "id", "seen_at")}
                for r in metrics.rows(root / FILE) if r.get("kind") == "outcome"}
    novel = []
    for row in rows:
        values = {k: v for k, v in row.items() if k not in ("kind", "id", "seen_at")}
        if previous.get(row["id"]) != values:
            novel.append(row)
    if novel:
        with (root / FILE).open("a", encoding="utf-8") as stream:
            for row in novel:
                stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def tail_rows(path, count=1024 * 1024):
    """Read complete recent JSONL records without reopening entire live logs each minute."""
    with path.open("rb") as stream:
        start = max(0, stream.seek(0, 2) - count)
        stream.seek(start)
        if start:
            stream.readline()
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def refresh_steps(root, now):
    """Keep per-step evidence current between the full metaharness cycles."""
    log = root / "agent/logs/react.jsonl"
    if not log.is_file():
        return
    data = {
        "react": list(tail_rows(log)),
        "look": list(metrics.rows(root / "agent/data/look_windows.jsonl")),
        "book": [r for r in tail_rows(root / "agent/data/book.jsonl")
                 if isinstance(r.get("balance"), (int, float)) and "ts" in r],
    }
    collect(root, data, now)


def path_counts(data, begin, now):
    actions = [r["action"] for r in data["react"] if begin <= r.get("ts", 0) < now and r.get("action")]
    path = Counter()
    for i, action in enumerate(actions):
        if action != "look":
            continue
        after = i + 1
        if after == len(actions):
            path["unfinished"] += 1
            continue
        first = actions[after]
        if first in {"buy", "price", "forum"}:
            path["direct"] += 1
        elif first == "customers":
            end = after + 1
            while end < len(actions) and actions[end] == "customers":
                end += 1
            if end == len(actions):
                path["unfinished"] += 1
            elif actions[end] == "sleep":
                path["customers_sleep"] += 1
                path["customers_sleep_exact"] += end == after + 1
            else:
                path["other"] += 1
        else:
            path["other"] += 1
    n = sum(path[k] for k in ("direct", "customers_sleep", "other"))
    return {"n": n, "direct": path["direct"], "customers_sleep": path["customers_sleep"],
            "customers_sleep_exact": path["customers_sleep_exact"], "other": path["other"],
            "unfinished": path["unfinished"]}


def transition_rows(data, measured, summarize):
    groups = defaultdict(list)
    for row in data["react"]:
        episode = row.get("_episode")
        if not episode or not episode["previous"]:
            continue
        label = f"{episode['previous']} → {episode['action']}"
        groups[episode["state"], label].append(measured.get(episode["id"], {}))
    result = []
    for (state, label), samples in sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0])):
        actions = label.split(" → ", 1)
        tail = actions[1]
        totals, _ = summarize({(state, tail): samples})
        outcomes = totals[0]["outcomes"]
        n = len(samples)
        text = f"{label} {n}건 · " + (", ".join(f"{k} {v}" for k, v in outcomes.items()) or "아직 모름")
        result.append({"state": state, "transition": label, "n": n, "outcomes": outcomes, "line": text})
    return result
