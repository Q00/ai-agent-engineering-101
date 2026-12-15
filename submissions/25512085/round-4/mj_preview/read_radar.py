"""Run unbuffered via trusted IAP SSH, not as a service. Reads one file, writes only stdout."""

import json
import math
from pathlib import Path
import time


SOURCE = Path("/home/comalswjd/round4-work/submissions/25512085/round-4/app/live_market.json")


def scalar(v):
    if type(v) is bool or type(v) in (int, float) and math.isfinite(v):
        return v
    if type(v) is str and len(v) <= 32 and all(c.isalnum() or c in " _-" for c in v):
        return v
    return None


def run():
    deadline = time.monotonic() + 3600
    prior, seen, closed = set(), set(), set()
    while time.monotonic() < deadline:
        t = time.time()
        row = {"read_at": t}
        try:
            with SOURCE.open(encoding="utf-8") as stream:
                value = json.load(stream)
            row["shop_match"] = value.get("shop") == "온종일마트"
            row["error"] = "upstream_error" if value.get("error") else None
            for keys, src in [(("ts", "stock_skus", "stock_units"), value),
                              (("open", "now", "opens_at", "closes_at"), value.get("restock") or {}),
                              (("weekday", "part", "weather", "market_day", "payday"), value.get("village") or {})]:
                row.update({k: scalar(src.get(k)) for k in keys})
        except (OSError, ValueError, AttributeError, TypeError):
            row["error"] = "file_unavailable"
        print(json.dumps(row, ensure_ascii=True, allow_nan=False, separators=(",", ":")), flush=True)
        n, a, b, flag = (row.get(k) for k in ("now", "opens_at", "closes_at", "open"))
        if (not row["error"] and row.get("shop_match") is True and type(flag) is bool
                and all(type(v) is int for v in (n, a, b)) and abs(n-t) <= 120):
            if not flag:
                if n < a:
                    prior.add((a, b))
                closed.update(span for span in seen if n >= span[1])
            elif a <= n < b and (a, b) in prior:
                seen.add((a, b))
        if len(closed) >= 2 and t >= sorted(closed)[1][1] + 75:
            break
        time.sleep(5)


if __name__ == "__main__":
    run()
