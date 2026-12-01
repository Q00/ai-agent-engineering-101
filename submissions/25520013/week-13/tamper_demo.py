"""Shows that verify.py rejects tampered logs. Writes tampered copies of logs/ and source/ to a temp dir, never to the originals.

    uv run python tamper_demo.py

Exit code 0 only if verify.py fails on every tampered copy (and passes on the original).
"""

import base64
import hashlib
import hmac
import json
import shutil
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


def case_naive_edit(e2e, rf, src):
    """Raise the shop's credit in T1's ledger by 1,000 without touching hashes."""
    seller = find(e2e, "T1.2", "transaction-contract")["payload"]["body"]["parties"]["seller"]
    for e in find(e2e, "T1.4", "ledger")["payload"]["new_entries"]:
        if e["acct"] == seller:
            e["delta"] += 1000


def case_refund_by_deletion(e2e, rf, src):
    """Refund by deleting T1's payment entries from the ledger snapshot, then rechain."""
    lg = find(rf, "R2", "ledger")["payload"]
    cid = lg["contract_id"]
    lg["all_entries"] = [e for e in lg["all_entries"] if not (e["txn"] == cid and e["kind"] == "payment")]
    rechain(e2e, rf)


def case_contract_amount(e2e, rf, src):
    """Lower T1's contract total by 10,000, recompute the contract hash, both demo HMAC tags and the chain."""
    keys = json.loads((HERE / "config" / "demo_keys.json").read_text(encoding="utf-8"))
    ct = find(e2e, "T1.2", "transaction-contract")["payload"]
    ct["body"]["offer"]["total"] -= 10000
    ct["body"]["offer"]["unit_price"] -= 10000
    ct["hash"] = digest(ct["body"])
    ct["auth_tags"] = {k: hmac.new(keys[k].encode(), canonical(ct["body"]), hashlib.sha256).hexdigest() for k in ("buyer", "seller")}
    rechain(e2e, rf)


def case_forged_checkout(e2e, rf, src):
    """Lower the price inside a copy of source/checkout.jwt (signature left as is)."""
    jwt = (src / "checkout.jwt").read_text(encoding="utf-8").strip()
    head, body, sig = jwt.split(".")
    payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    payload["price"] -= 10000
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()).decode().rstrip("=")
    (src / "checkout.jwt").write_text(f"{head}.{body}.{sig}\n", encoding="utf-8")


def run_verify(e2e_path, rf_path, src_dir):
    cmd = [sys.executable, str(HERE / "verify.py"), "--e2e", str(e2e_path), "--refund", str(rf_path), "--source", str(src_dir)]
    out = subprocess.run(cmd, capture_output=True, text=True)
    fails = [l for l in out.stdout.splitlines() if l.startswith("FAIL")]
    return out.returncode, fails, out.stdout.splitlines()[-2:]


def main() -> int:
    ok = True
    rc, _, tail = run_verify(HERE / "logs" / "e2e.jsonl", HERE / "logs" / "refund.jsonl", HERE / "source")
    print(f"original logs: verify exit {rc} | {tail[0]}")
    ok &= rc == 0
    with tempfile.TemporaryDirectory() as tmp:
        for case in (case_naive_edit, case_refund_by_deletion, case_contract_amount, case_forged_checkout):
            e2e, rf = load()
            d = Path(tmp) / case.__name__
            shutil.copytree(HERE / "source", d / "source")
            case(e2e, rf, d / "source")
            for name, recs in (("e2e.jsonl", e2e), ("refund.jsonl", rf)):
                (d / name).write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in recs), encoding="utf-8")
            rc, fails, tail = run_verify(d / "e2e.jsonl", d / "refund.jsonl", d / "source")
            print(f"\n{case.__name__}: {case.__doc__.strip()}")
            print(f"  verify exit {rc} | {tail[0]}")
            for f in fails:
                print("   ", f)
            ok &= rc == 1
    print("\nTAMPER DEMO OK: every tampered copy was rejected" if ok else "\nTAMPER DEMO FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
