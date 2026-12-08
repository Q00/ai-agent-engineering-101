"""Build the one-line ready-meal fix. Never edit the installed tool or its manifest."""
import argparse
import hashlib
from pathlib import Path

ROUND = Path(__file__).resolve().parents[2]
SOURCE = ROUND / "tools/sales_handler/logic.py"
BASE = "3a49f3e20509d0a8784d94ac191eb354f0da50d33e01a9ea7e4cca029cfa7503"
FIX = "43356831beb79044c1c49d418b137d9e7cc0b6f006e4ca16c92e15ae31e37eb2"


def fixed(raw):
    sha = lambda b: hashlib.sha256(b).hexdigest()
    if sha(raw) != BASE:
        raise ValueError("not the reviewed sales v90 base")
    lines = raw.splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines[:-1])
            if line.startswith(b"  dish=re.search(") and lines[i + 1].startswith(b" if dish:")]
    if len(hits) != 1:
        raise ValueError("unexpected dish assignment")
    # Parse the dish regardless of whether the optional pack filter ran.
    lines[hits[0]] = lines[hits[0]][1:]
    out = b"".join(lines)
    if sha(out) != FIX:
        raise ValueError("candidate hash mismatch")
    compile(out, "sales_handler/logic.py", "exec")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_file", type=Path, help="new inactive output file; refuses overwrite")
    args = parser.parse_args()
    candidate = fixed(SOURCE.read_bytes())
    with args.new_file.open("xb") as f:
        f.write(candidate)
    print(FIX)
