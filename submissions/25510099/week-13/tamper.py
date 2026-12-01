#!/usr/bin/env python3
"""verify.py가 고친 기록을 잡아내는지 보는 시험. 원본 로그는 건드리지 않고 복사본만 고친다.

  naive : 첫 정산의 플랫폼 수수료 항목을 +100원 고친다. 해시 사슬은 그대로 둔다.
  rechain: 같은 수정을 하고 그 줄부터 끝까지 해시 사슬을 다시 계산한다 (사슬만으로는 못 잡는 경우).

Usage: python tamper.py [logs/transactions.jsonl] --out-dir /tmp/somewhere
"""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?", default=str(HERE / "logs" / "transactions.jsonl"))
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    recs = [json.loads(l) for l in Path(args.log).read_text(encoding="utf-8").splitlines() if l.strip()]
    i = next(n for n, x in enumerate(recs) if x["kind"] == "settlement")
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    for mode in ("naive", "rechain"):
        copy = json.loads(json.dumps(recs))
        for e in copy[i]["data"]["entries"]:
            if e["acct"] == "platform":
                e["delta"] += 100
        if mode == "rechain":
            prev = copy[i - 1]["hash"] if i else "0" * 64
            for x in copy[i:]:
                x["prev"] = prev
                x["hash"] = digest({k: v for k, v in x.items() if k != "hash"})
                prev = x["hash"]
        path = out / f"tampered-{mode}.jsonl"
        path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in copy), encoding="utf-8")
        print(f"{mode}: #{i} ({copy[i]['txn']}) 플랫폼 수수료 +100원 → {path}")


if __name__ == "__main__":
    main()
