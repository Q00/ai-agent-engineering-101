"""Stdlib-only cron consumer for the recurring 100 tOKRW procurement window.

Silent unless a review actually ran. Never pays or picks SKU/price itself; it only
invokes `recurring_trade_runtime.py review`, which owns the lease and AI choice.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
RESTOCK_URL = "https://market.ourolabs.ai/api/restock"
MIN_INTERVAL = 1800
LOCK = HERE / "window_consumer.lock"
LAST = HERE / "consumer-last-review.json"
RUNS = HERE / "consumer-runs"
# Interpreter-locating variables leaked from the launching (Hermes 3.14) runtime;
# the project 3.12 venv must not import another interpreter's compiled packages.
FOREIGN_PY_ENV = ("PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE", "__PYVENV_LAUNCHER__")


def write_atomic(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def window_state():
    """Returns (open, opens_at). Any fetch/parse failure counts as closed."""
    try:
        with urllib.request.urlopen(RESTOCK_URL, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return False, None
    if not isinstance(data, dict):
        return False, None
    is_open = data.get("open") is True or str(data.get("status", "")).lower() == "open"
    opens_at = data.get("opens_at")
    return is_open, opens_at if isinstance(opens_at, (int, float, str)) else None


def activated() -> bool:
    act = read_json(HERE / "PARENT_ACTIVATION_C.json")
    return isinstance(act, dict) and act.get("accepted") is True


def last_at() -> float:
    data = read_json(LAST)
    if isinstance(data, dict) and isinstance(data.get("at"), (int, float)):
        return float(data["at"])
    return 0.0


def child_env(base=None) -> dict:
    env = dict(os.environ if base is None else base)
    for name in list(env):
        if name.upper() in FOREIGN_PY_ENV:
            del env[name]
    env["PYTHONNOUSERSITE"] = "1"
    return env


def sanitize_stdout(text: str) -> dict:
    """Keep only outcome/opens_at from the expected JSON outcome line."""
    for line in reversed(text.strip().splitlines()):
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            out = {}
            for key in ("outcome", "opens_at"):
                val = obj.get(key)
                if isinstance(val, (str, int, float, bool)) or val is None:
                    out[key] = val
            return out
    return {"outcome": None}


def classify(exit_code: int, outcome) -> str:
    oc = str(outcome or "").lower()
    if exit_code == 0 and oc == "executed":
        return "재고 검토 도구 호출 완료 (매입·정산 성공 여부는 별도 확인)"
    if exit_code == 0 and oc:
        return f"재고 검토 완료: {oc}"
    return f"재고 검토 실패: outcome={oc or 'unknown'}"


def main(argv) -> int:
    dry = "--dry-run" in argv
    is_open, opens_at = window_state()
    if not is_open:
        if dry:
            print(json.dumps({"eligible": False, "reason": "window_closed", "opens_at": opens_at}))
        return 0
    if not activated():
        if dry:
            print(json.dumps({"eligible": False, "reason": "not_activated"}))
        return 0
    now = time.time()
    if now - last_at() < MIN_INTERVAL:
        if dry:
            print(json.dumps({"eligible": False, "reason": "recently_reviewed"}))
        return 0
    if dry:
        print(json.dumps({"eligible": True, "reason": "would_review_not_run"}))
        return 0

    try:
        fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return 0
    try:
        os.write(fd, f"{os.getpid()} {int(now)}\n".encode())
        os.close(fd)
        if time.time() - last_at() < MIN_INTERVAL:
            return 0
        write_atomic(LAST, {"at": int(time.time())})
        argv_run = [
            str(ROOT / ".venv" / "Scripts" / "python.exe"),
            str(ROOT / "recurring_trade_runtime.py"),
            "review",
            "--root",
            str(ROOT),
        ]
        started = time.time()
        try:
            proc = subprocess.run(argv_run, cwd=str(ROOT), stdin=subprocess.DEVNULL,
                                  env=child_env(), capture_output=True, text=True, timeout=240)
            exit_code, out, err_present = proc.returncode, proc.stdout or "", bool(proc.stderr)
        except subprocess.TimeoutExpired as exc:
            exit_code, out, err_present = -1, "", bool(exc.stderr)
            out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        except OSError:
            exit_code, out, err_present = -2, "", False
        result = sanitize_stdout(out)
        RUNS.mkdir(exist_ok=True)
        write_atomic(RUNS / f"run-{time.time_ns()}.json", {
            "argv": argv_run,
            "exit": exit_code,
            "started": started,
            "duration_s": round(time.time() - started, 3),
            "stdout": result,
            "stderr_present": err_present,
        })
        msg = classify(exit_code, result.get("outcome"))
        if exit_code != 0 and result.get("opens_at") is not None:
            msg += f" opens_at={result['opens_at']}"
        print(msg)
        return 0 if exit_code == 0 else 1
    finally:
        try:
            LOCK.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
