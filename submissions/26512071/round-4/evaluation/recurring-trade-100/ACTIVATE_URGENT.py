"""Parent-run activation for the recurring 100 tOKRW procurement mandate.

Verifies PARENT_RELEASE_URGENT.json hashes before any write, checks the existing
ledger provision (never initializes/resets), then writes PARENT_ACTIVATION_C.json,
flips OWNER_APPROVAL.execution_accepted and records ACTIVATION_APPLIED.json.
No funds moved, no restart, no cron changes.
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent

REQUIRED = (
    "recurring_trade_guard.py",
    "recurring_trade_runtime.py",
    "restock_price_integration.py",
    "tools/safe_restock_100/logic.py",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_atomic(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def fail(reason: str) -> int:
    print(json.dumps({"ok": False, "reason": reason}, ensure_ascii=False))
    return 1


def main() -> int:
    try:
        release = json.loads((HERE / "PARENT_RELEASE_URGENT.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return fail(f"release_unreadable:{type(exc).__name__}")
    if not isinstance(release, dict) or release.get("accepted") is not True:
        return fail("release_not_accepted")
    files = release.get("files")
    if not isinstance(files, dict) or not files:
        return fail("release_files_empty")
    norm = {str(k).replace("\\", "/"): v for k, v in files.items()}
    missing = [r for r in REQUIRED if r not in norm]
    if missing:
        return fail("release_missing:" + ",".join(missing))
    for rel, expected in norm.items():
        p = (ROOT / rel).resolve()
        if ROOT not in p.parents or not p.is_file():
            return fail(f"file_missing:{rel}")
        if not isinstance(expected, str) or sha(p) != expected.lower():
            return fail(f"hash_mismatch:{rel}")

    try:
        provision = json.loads((HERE / "PARENT_PROVISIONED.json").read_text(encoding="utf-8"))
        init_id = provision["init_id"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return fail(f"provision_unreadable:{type(exc).__name__}")
    if not init_id:
        return fail("provision_init_id_empty")

    sys.path.insert(0, str(ROOT))
    import recurring_trade_guard as rg
    import recurring_trade_runtime as rt

    ledger = rg.RecurringLedger(ROOT)
    if ledger.init_id() != init_id:
        return fail("ledger_init_id_mismatch")
    snap = ledger.snapshot()
    unresolved = snap.get("unresolved") if isinstance(snap, dict) else getattr(snap, "unresolved", None)
    if unresolved:
        return fail("ledger_unresolved_nonempty")

    approval_path = HERE / "OWNER_APPROVAL.json"
    try:
        approval = json.loads(approval_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return fail(f"owner_approval_unreadable:{type(exc).__name__}")
    if not isinstance(approval, dict):
        return fail("owner_approval_not_object")

    activation = {
        "schema": "recurring-trade-parent-activation-v1",
        "mandate_id": "recurring-procurement-100-v1",
        "accepted": True,
        "guard_sha256": sha(ROOT / "recurring_trade_guard.py"),
        "runtime_sha256": sha(ROOT / "recurring_trade_runtime.py"),
        "b1_sha256": sha(ROOT / "restock_price_integration.py"),
        "executor_logic_sha256": [sha(ROOT / "tools/safe_restock_100/logic.py")],
        "init_id": init_id,
    }
    write_atomic(HERE / "PARENT_ACTIVATION_C.json", activation)
    if rt.load_activation(ROOT) is None:
        return fail("load_activation_none_after_write")

    approval["execution_accepted"] = True
    write_atomic(approval_path, approval)

    applied = {
        "at": int(time.time()),
        "activation_sha256": sha(HERE / "PARENT_ACTIVATION_C.json"),
        "owner_approval_sha256": sha(approval_path),
        "release_files": norm,
        "init_id": init_id,
        "no_money_moved": True,
        "restart": False,
        "cron_changed": False,
    }
    write_atomic(HERE / "ACTIVATION_APPLIED.json", applied)
    print(json.dumps({"ok": True, "activated": True, "no_money_moved": True}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
