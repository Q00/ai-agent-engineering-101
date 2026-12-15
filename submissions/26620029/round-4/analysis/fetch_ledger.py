"""Download Round 3's public ledger for a time window and keep the rows the Round 4 playbook needs.

usage: python3 fetch_ledger.py OUT.jsonl START_TS END_TS
Keeps kinds settle, broken, supply, expire, result (stars and reviews). Pages are 500 rows; the start seq is found by
bisection on ts.
"""
import json
import sys
import time
import urllib.request

M = "https://market.ourolabs.ai"
KEEP = {"settle", "broken", "supply", "expire", "result"}


def page(after):
    for i in range(5):
        try:
            with urllib.request.urlopen(f"{M}/api/ledger?after={after}", timeout=60) as r:
                return json.load(r)
        except Exception as e:  # network hiccup: wait and retry
            print("retry", after, type(e).__name__, file=sys.stderr)
            time.sleep(3 * (i + 1))
    raise SystemExit(f"cannot read page after {after}")


def first_seq_at(ts, hi):
    lo = 0
    while hi - lo > 500:
        mid = (lo + hi) // 2
        rows = page(mid)
        if rows and rows[0]["ts"] < ts:
            lo = mid
        else:
            hi = mid
    return lo


def main():
    out, start, end = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
    head = page(-1)[-1]["seq"]
    after = first_seq_at(start, head)
    n = kept = 0
    with open(out, "w", encoding="utf-8") as f:
        while True:
            rows = page(after)
            if not rows:
                break
            after = rows[-1]["seq"]
            n += 1
            for e in rows:
                if start <= e["ts"] < end and e["kind"] in KEEP:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
                    kept += 1
            if rows[-1]["ts"] >= end or len(rows) < 500:
                break
            if n % 200 == 0:
                print(f"pages {n}, kept {kept}, at {time.strftime('%m-%d %H:%M', time.gmtime(rows[-1]['ts'] + 9 * 3600))} KST",
                      flush=True)
    print(f"done: pages {n}, kept {kept}")


if __name__ == "__main__":
    main()
