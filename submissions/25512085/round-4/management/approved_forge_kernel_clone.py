"""Launch only the reviewed test entry in a dedicated AppContainer clone."""
import json
from pathlib import Path
import re
import sys

import isolated_run as kernel


def main():
    root = Path(__file__).resolve().parent.parent
    if not re.fullmatch(r"AquariumForgeClone-[a-f0-9]{32}", root.name):
        raise ValueError("not a unique clone")
    kernel.NAME = root.name
    if sys.argv[1:] == ["--sid"]:
        kernel.main()
        return
    runtime = root / "runtime"
    job = root / "job"
    receipt = job / "receipt"
    result = {}
    try:
        with open("NUL", "rb") as empty, (receipt / "child.log").open("xb") as output:
            result = kernel.run(runtime, job / "work", runtime / "approved_forge_fixture_runner.py",
                                [str(job)], "S-1-5-19", (empty, output))
    except Exception as exc:
        result = {"error": type(exc).__name__, "winerror": getattr(exc, "winerror", None),
                  "stage": str(exc.args[-1]) if exc.args else None}
    with (receipt / "launcher.json").open("x", encoding="utf-8") as f:
        json.dump(result, f)
    sys.exit(0 if result.get("exit") == 0 else 1)


if __name__ == "__main__":
    main()
