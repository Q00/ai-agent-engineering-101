"""Build the inactive, harness-only overlay. Never edit the working or running kit."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
BASE = "df87e54500b6ec4529d67171e263562eeb8f42f1"
KIT = "submissions/25512085/round-4/kit/agent_kit.py"
PIN = "e1d1fa8935b983da1b9a83ecac54bb1154b6278e1a6e3127f415d61b2c4a38db"


def files():
    import model_fix
    import policy_fix
    import react_fix
    data = subprocess.check_output(["git", "cat-file", "blob", f"{BASE}:{KIT}"], cwd=REPO)
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("production base hash mismatch")
    source = data.decode("utf-8")
    for transform in (react_fix.apply, model_fix.apply, policy_fix.apply):
        source = transform(source)
    compile(source, "agent_kit.py", "exec")
    return {"agent_kit.py":source.encode("utf-8"),
            "sync_policy_trust.json":(HERE/"sync_policy_trust.json").read_text(encoding="utf-8").encode("utf-8")}


def build(path):
    # Use a fresh directory so this cannot act as an update of a running kit.
    payload = files()
    path.mkdir(exist_ok=False)
    for name, data in payload.items():
        with (path/name).open("xb") as out:
            out.write(data)
    return {name:hashlib.sha256(data).hexdigest() for name,data in payload.items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("new_directory", type=Path)
    args = p.parse_args()
    print(json.dumps({"base":PIN,"candidate":build(args.new_directory)},sort_keys=True))
