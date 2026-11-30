"""Week 13: does verify.py catch a changed log? Three tampered copies of a transaction log, each must fail.

  python3 tamper_test.py [logs/transaction-o-e33a0fcaf8d0.jsonl]

The copies live in a temporary folder; the log itself is never touched. Exit 0 only when the original passes and
every tampered copy fails.
"""
import json, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "logs" / "transaction-o-e33a0fcaf8d0.jsonl"


def step(rows, name):
    return next(r for r in rows if r["step"] == name)


CASES = {
    "settled amount 2180 -> 2000": lambda r: step(r, "settled")["event"].__setitem__("amount", 2000),
    "settled entries removed from the refund ledger": lambda r: step(r, "refunded").__setitem__("entries", step(r, "refunded")["entries"][3:]),
    "contract total 2180 -> 2100": lambda r: step(r, "contracted")["body"]["offer"].__setitem__("total", 2100),
}


def verify(path):
    p = subprocess.run([sys.executable, "-I", str(HERE / "verify.py"), str(path)], capture_output=True, text=True)
    fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL")]
    return p.returncode, fails


def main():
    rows = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
    code, _ = verify(LOG)
    ok = code == 0
    print(f"{'PASS' if ok else 'FAIL'}  original log passes verify.py")
    with tempfile.TemporaryDirectory() as d:
        for name, change in CASES.items():
            r = json.loads(json.dumps(rows)); change(r)
            p = Path(d) / "t.jsonl"
            p.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in r), encoding="utf-8")
            code, fails = verify(p)
            caught = code != 0
            ok &= caught
            print(f"{'PASS' if caught else 'FAIL'}  tampered '{name}' is caught: " + "; ".join(f[6:] for f in fails))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
