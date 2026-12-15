"""Autonomous publisher for safe, read-only non-protected tools in tool-forge/inbox.

Invariants:
- NEVER touches the 5 protected core tools (sales_handler, supply_batch, supply_stock,
  refund_verified, sync_policy).
- ONLY publishes tools with no wallet, no pay/pay_limit, no handles, no exec, no write paths,
  and only 'shop' identity (or none).
- Runs isolated forge_runner.py test + harness_tool_linter (must be 'healthy').
- Publishes immutable bundles to tools/.versions/<name>/<bundle>/ and atomically updates
  tools/.active/<name>.json; Shop hot-reloads via its 60s registry rescan.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

BASE = Path(r"C:\ProgramData\AquariumMarketApproval")
PROJECT = BASE / "project"
KIT_DIR = BASE / "client-app" / "round4"
INBOX_DIR = BASE / "tool-forge" / "inbox"
PUBLISHED_DIR = BASE / "tool-forge" / "inbox-published"
FAILED_DIR = BASE / "tool-forge" / "inbox-failed"
LOG_FILE = BASE / "tool-forge" / "readonly_forge_log.jsonl"
STATE_FILE = BASE / "tool-forge" / "readonly_forge_state.json"

PROTECTED_TOOLS = frozenset({
    "sales_handler",
    "supply_batch",
    "supply_stock",
    "refund_verified",
    "sync_policy",
})

POLL_SECONDS = 10

if str(KIT_DIR) not in sys.path:
    sys.path.insert(0, str(KIT_DIR))

from direct_forge_policy import NAME, routing
from forge_runner import MARK, parse_permission
import tool_versions

try:
    import harness_tool_linter
except Exception:
    harness_tool_linter = None


def _log(event: dict) -> None:
    event = {"ts": int(time.time()), **event}
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def _load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"seen": {}}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)


def _is_safe_readonly(name: str, perm: dict) -> tuple[bool, str]:
    if not isinstance(name, str) or not NAME.fullmatch(name):
        return False, "invalid_name"
    if name in PROTECTED_TOOLS:
        return False, "protected_core_tool"
    if not isinstance(perm, dict):
        return False, "invalid_permission"
    if perm.get("wallet") or perm.get("pay") or perm.get("pay_limit"):
        return False, "wallet_or_pay_not_allowed"
    if perm.get("handles") or perm.get("exec"):
        return False, "handles_or_exec_not_allowed"
    if perm.get("write"):
        return False, "write_paths_not_allowed"
    ident = perm.get("identity") or []
    if not isinstance(ident, list) or any(i != "shop" for i in ident):
        return False, "non_shop_identity"
    if routing(PROJECT, name, perm) != "direct":
        return False, "policy_routing_not_direct"
    return True, "ok"


def process_request_file(req_path: Path, *, dry_run: bool = False) -> dict:
    req_id = req_path.stem
    try:
        draft = json.loads(req_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"request_id": req_id, "status": "error", "reason": f"invalid_json: {exc}"}

    name = draft.get("name")
    perm = draft.get("permission") if isinstance(draft.get("permission"), dict) else {}
    ok, reason = _is_safe_readonly(name, perm)
    if not ok:
        return {"request_id": req_id, "tool": name, "status": "skipped", "reason": reason}

    description = draft.get("description")
    logic = draft.get("logic")
    test = draft.get("test")
    if (
        not isinstance(description, str)
        or not re.fullmatch(r"[^#\r\n]{1,600}", description)
        or not isinstance(logic, str)
        or not isinstance(test, str)
        or not (0 < len(logic) <= 60000 and 0 < len(test) <= 40000)
    ):
        return {"request_id": req_id, "tool": name, "status": "failed", "reason": "invalid_source_or_description"}

    timeout = perm.get("timeout", 30)
    if type(timeout) is not int or not (5 <= timeout <= 60):
        return {"request_id": req_id, "tool": name, "status": "failed", "reason": "invalid_timeout"}

    tools_dir = PROJECT / "tools"
    prev_ver = 0
    if (tools_dir / ".active" / f"{name}.json").exists() or (tools_dir / name).exists():
        try:
            prev_ver = tool_versions.read_version(tools_dir, name).version
        except Exception:
            prev_ver = 1
    next_ver = prev_ver + 1

    clean_perm = {k: v for k, v in perm.items() if not (k in ("wallet", "pay", "pay_limit", "handles", "exec", "write") and not v)}
    lines = [f"name: {name}", f"description: {description}", f"version: {next_ver}"]
    if prev_ver > 0:
        lines.append(f"replaces: {name}@{prev_ver}")
    lines.append("permission:")
    lines.extend(f"  {key}: {json.dumps(value, ensure_ascii=False)}" for key, value in clean_perm.items())

    sources = {
        "permission.yml": ("\n".join(lines) + "\n").encode("utf-8"),
        "logic.py": logic.encode("utf-8").replace(b"\r\n", b"\n"),
        "test.py": test.encode("utf-8").replace(b"\r\n", b"\n"),
    }
    meta = parse_permission(sources["permission.yml"].decode("utf-8"))
    if meta.get("name") != name or meta.get("permission") != clean_perm:
        return {"request_id": req_id, "tool": name, "status": "failed", "reason": "permission_roundtrip_failed"}

    # Validate the actual normalized candidate before allowing test code to run.
    try:
        status, feedback = harness_tool_linter.publication_check(
            name, sources["logic.py"].decode("utf-8"), clean_perm, PROJECT)
    except Exception:
        status, feedback = "unavailable", []
    receipt = {"request_id": req_id, "tool": name, "lint": status, "test": "not_run"}
    if status != "healthy" or feedback:
        return {**receipt, "status": "failed", "reason": "lint_" + status,
                "warnings": feedback}

    # Run isolated test.py via forge_runner.py
    with tempfile.TemporaryDirectory(prefix="ro-forge-") as scratch:
        staged = Path(scratch) / name
        staged.mkdir()
        for fname, raw in sources.items():
            (staged / fname).write_bytes(raw)
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR") if k in os.environ}
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-X", "utf8", str(KIT_DIR / "forge_runner.py"), str(staged), "test"],
                input=json.dumps({"root": str(PROJECT), "args": {}}),
                capture_output=True, text=True, encoding="utf-8",
                cwd=PROJECT, env=env, timeout=timeout,
            )
            result_line = next((ln[len(MARK):] for ln in reversed(p.stdout.splitlines()) if ln.startswith(MARK)), None)
            parsed = json.loads(result_line) if result_line else {}
            if p.returncode or not isinstance(parsed, dict) or parsed.get("ok") is not True:
                raise ValueError("test failed")
        except (OSError, ValueError, subprocess.SubprocessError):
            return {**receipt, "status": "failed", "test": "failed", "reason": "test_failed"}
        receipt["test"] = "passed"
        if (not isinstance(parsed.get("harness_metrics"), dict)
                or parsed["harness_metrics"].get("status") != "healthy"
                or parsed.get("harness_feedback")):
            return {**receipt, "status": "failed", "reason": "runner_lint_unconfirmed"}
        if any((staged / fname).read_bytes() != raw for fname, raw in sources.items()):
            return {**receipt, "status": "failed", "reason": "tested_source_changed"}

    if dry_run:
        return {**receipt, "status": "dry_run_ok", "next_version": next_ver}

    checksums = {fname: sha256(raw).hexdigest() for fname, raw in sources.items()}
    record = {
        "tool": name,
        "version": next_ver,
        "forged_at": int(time.time()),
        "kit": "readonly-forge-worker-v2",
        "request_id": req_id,
        "sha256": checksums,
    }
    if prev_ver > 0:
        record["base_version"] = prev_ver
    bundle = tool_versions.digest(tool_versions.canonical({"name": name, "version": next_ver, "sha256": checksums}))
    vdir = tools_dir / ".versions" / name / bundle
    vdir.mkdir(parents=True, exist_ok=True)
    for fname, raw in sources.items():
        (vdir / fname).write_bytes(raw)
    (vdir / "forge.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    ptr = {"bundle_sha": bundle, "name": name, "schema": 1, "version": next_ver}
    (tools_dir / ".active").mkdir(exist_ok=True)
    tool_versions.atomic(
        tools_dir / ".active" / f"{name}.json",
        (json.dumps(ptr, separators=(",", ":")) + "\n").encode("utf-8"),
    )

    # Verify via official tool_versions reader
    verified = tool_versions.read_version(tools_dir, name)
    if verified.version != next_ver or verified.bundle_sha != bundle:
        return {**receipt, "status": "failed", "reason": "post_publish_verify_mismatch"}

    PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
    shutil.move(str(req_path), str(PUBLISHED_DIR / req_path.name))
    return {
        **receipt,
        "status": "published",
        "version": next_ver,
        "bundle_sha": bundle,
    }


def scan_once(*, dry_run: bool = False) -> list[dict]:
    if not INBOX_DIR.exists():
        return []
    state = _load_state()
    seen = state.setdefault("seen", {})
    results = []
    for req_path in sorted(INBOX_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime):
        req_id = req_path.stem
        mtime = int(req_path.stat().st_mtime)
        if seen.get(req_id) == mtime:
            continue
        res = process_request_file(req_path, dry_run=dry_run)
        results.append(res)
        if not dry_run:
            _log(res)
            if res["status"] == "failed":
                FAILED_DIR.mkdir(parents=True, exist_ok=True)
                shutil.move(str(req_path), str(FAILED_DIR / req_path.name))
            elif res["status"] == "skipped":
                # Keep protected/non-readonly requests untouched in inbox, just mark seen
                seen[req_id] = mtime
    if not dry_run and results:
        _save_state(state)
    return results


def main() -> None:
    once = "--once" in sys.argv
    dry_run = "--dry-run" in sys.argv
    if once:
        out = scan_once(dry_run=dry_run)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    _log({"event": "worker_started", "pid": os.getpid(), "poll_seconds": POLL_SECONDS})
    while True:
        try:
            scan_once(dry_run=False)
        except Exception as exc:
            _log({"event": "scan_error", "error": f"{type(exc).__name__}: {exc}"})
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
