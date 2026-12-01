"""Shows that verify.py rejects tampered logs. Writes tampered copies to a temp dir, never to logs/.

    uv run python tamper_demo.py

Exit code 0 only if verify.py fails on every tampered copy (and passes on the original).
"""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def canonical(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(x) -> str:
    return hashlib.sha256(canonical(x)).hexdigest()


def load():
    read = lambda p: [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]  # noqa: E731
    return read(HERE / "logs" / "e2e.jsonl"), read(HERE / "logs" / "refund.jsonl")


def rechain(e2e, rf):
    """What a careful forger would do: recompute every record_hash so the chain itself looks intact."""
    prev = "0" * 64
    for rec in e2e + rf:
        rec["prev_hash"] = prev
        rec["record_hash"] = digest({k: v for k, v in rec.items() if k != "record_hash"})
        prev = rec["record_hash"]


def find(recs, step, kind):
    return next(r for r in recs if r["step"] == step and r["kind"] == kind)


def case_naive_edit(e2e, rf):
    """Raise the seller's credit in T2's ledger by 1,000 without touching hashes."""
    for e in find(e2e, "T2.4", "ledger")["payload"]["new_entries"]:
        if e["acct"].startswith("seller:"):
            e["delta"] += 1000


def case_refund_by_deletion(e2e, rf):
    """Refund by deleting T2's payment entries from the ledger snapshot, then rechain."""
    lg = find(rf, "R2", "ledger")["payload"]
    cid = lg["contract_id"]
    lg["all_entries"] = [e for e in lg["all_entries"] if not (e["txn"] == cid and e["kind"] == "payment")]
    rechain(e2e, rf)


def case_contract_amount(e2e, rf):
    """Lower T2's contract total by 10,000 and recompute the contract hash and the chain (not the HMAC tags)."""
    ct = find(e2e, "T2.2", "transaction-contract")["payload"]
    ct["body"]["offer"]["total"] -= 10000
    ct["hash"] = digest(ct["body"])
    rechain(e2e, rf)


def run_verify(e2e_path, rf_path):
    cmd = [sys.executable, str(HERE / "verify.py"), "--e2e", str(e2e_path), "--refund", str(rf_path)]
    out = subprocess.run(cmd, capture_output=True, text=True)
    fails = [l for l in out.stdout.splitlines() if l.startswith("FAIL")]
    return out.returncode, fails, out.stdout.splitlines()[-2:]


def main() -> int:
    ok = True
    rc, _, tail = run_verify(HERE / "logs" / "e2e.jsonl", HERE / "logs" / "refund.jsonl")
    print(f"original logs: verify exit {rc} | {tail[0]}")
    ok &= rc == 0
    with tempfile.TemporaryDirectory() as tmp:
        for case in (case_naive_edit, case_refund_by_deletion, case_contract_amount):
            e2e, rf = load()
            case(e2e, rf)
            d = Path(tmp) / case.__name__
            d.mkdir()
            for name, recs in (("e2e.jsonl", e2e), ("refund.jsonl", rf)):
                (d / name).write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in recs), encoding="utf-8")
            rc, fails, tail = run_verify(d / "e2e.jsonl", d / "refund.jsonl")
            print(f"\n{case.__name__}: {case.__doc__.strip()}")
            print(f"  verify exit {rc} | {tail[0]}")
            for f in fails:
                print("   ", f)
            ok &= rc == 1
    print("\nTAMPER DEMO OK: every tampered copy was rejected" if ok else "\nTAMPER DEMO FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
