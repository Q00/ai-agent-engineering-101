"""Measure observed supply windows, buy starts and sleep spans."""
from bisect import bisect_left, bisect_right
import re
import time

BUY_LOG = re.compile(rb"^\d{2}:\d{2}:\d{2} \[mind\] (?:buy|restock) \|")
SLEEP_LOG = re.compile(rb"^\d{2}:\d{2}:\d{2} \[mind\] sleeps (\d+) s:")
MIND_LOG = re.compile(rb"^\d{2}:\d{2}:\d{2} \[mind\] (?:\w+ \||run failed:|model call failed:)")
CLOCK = re.compile(rb"^(\d{2}):(\d{2}):(\d{2}) ")


def clock_lines(lines, now, since):
    clock = time.localtime(now)
    previous = 3600 * clock.tm_hour + 60 * clock.tm_min + clock.tm_sec
    midnight = int(now) - previous
    for line in reversed(lines):
        match = CLOCK.match(line)
        if not match:
            continue
        hour, minute, second = map(int, match.groups())
        stamp = 3600 * hour + 60 * minute + second
        if stamp - previous > 43200:
            midnight -= 86400
        previous = stamp
        observed = midnight + stamp
        if observed <= now:
            yield observed, line
            if observed < since:
                break


def buy_starts(lines, now, since, attempts=()):
    traced = sorted((row["ts"], row["source"]) for row in attempts
                    if isinstance(row.get("ts"), (int, float)) and row.get("source") in {"tool", "direct", "standing"})
    first_trace = traced[0][0] if traced else float("inf")
    starts = [stamp for stamp, source in traced if since <= stamp <= now and source != "tool"]
    earliest = None
    for stamp, line in clock_lines(lines, now, since):
        earliest = stamp
        if since <= stamp < first_trace and BUY_LOG.match(line):
            starts.append(stamp)
    return sorted(starts), earliest


def sleep_spans(lines, now, since, attempts=()):
    plan = []
    awakened = [row["ts"] for row in attempts if isinstance(row.get("ts"), (int, float))]
    for stamp, line in clock_lines(lines, now, since - 3600):
        match = SLEEP_LOG.match(line)
        if match:
            plan.append((stamp, stamp + int(match[1])))
        elif MIND_LOG.match(line):
            awakened.append(stamp)
    awakened.sort()
    spans = []
    for stamp, proposed in plan:
        i = bisect_right(awakened, stamp)
        end = min(proposed, awakened[i], now) if i < len(awakened) else min(proposed, now)
        spans.append((stamp, end))
    return spans


def missed_calls(openings, timing, width=90):
    starts, earliest = timing
    known = [stamp for stamp in openings if earliest is not None and earliest <= stamp]
    missed = []
    for stamp in known:
        index = bisect_left(starts, stamp)
        if index == len(starts) or starts[index] >= stamp + width:
            missed.append(stamp)
    return known, missed
