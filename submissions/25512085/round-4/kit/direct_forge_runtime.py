# ONJONGIL: Live owner grants and direct publication via the unchanged upstream runner.
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from uuid import uuid4

from direct_forge_policy import NAME, DirectForgeDenied, routing
from forge_owner_code import normalize
from forge_runner import MARK, parse_permission


def parse_owner_request(text):
    parts = text.split(None, 3)
    if len(parts) != 4 or parts[0] != "/forge" or not NAME.fullmatch(parts[2]):
        return None
    return parts[1], parts[2], parts[3]


def redact_owner_chat(text):
    if text.split(None, 1)[:1] != ["/forge"]:
        return text
    parsed = parse_owner_request(text)
    if not parsed:
        return "/forge [redacted]"
    code, name, instruction = parsed
    if normalize(code) is None:
        return "/forge [redacted]"
    # Redact repeated values, including an accidental appearance in the displayed tool name.
    return "/forge [redacted] " + (name + " " + instruction).replace(code, "[redacted]")[:1600]


def verify_broker(root, code, *, port=9089):
    # ONJONGIL: No verifier or editable attempt state exists in the Shop tool path.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        key = (root.parent / "mind-control" / "forge-ipc.key").read_bytes().strip().decode("ascii")
        if not re.fullmatch("[0-9a-f]{64}", key):
            return "unavailable"
        connection.request("POST", "/verify", json.dumps({"code": code}).encode("ascii"),
                           {"X-Local-Forge": key, "Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status == 200:
            state = json.loads(response.read(513)).get("status")
            if state in ("verified", "invalid", "locked"):
                return state
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    return "unavailable"


def check_owner_request(root, text, *, verify=verify_broker):
    """Keep the original proof out of events, prompt, logs and the result."""
    parsed = parse_owner_request(text)
    if parsed is None:
        return "invalid", None
    code, name, instruction = parsed
    state = verify(root, code)
    if state != "verified" or normalize(code) is None or code in name:
        return state if state != "verified" else "invalid", None
    return state, (name, instruction.replace(code, "[redacted]"))


def owner_request(root, text, *, verify=verify_broker):
    return check_owner_request(root, text, verify=verify)[1]


def publish(root, draft, kit_version):
    import tool_versions
    root = Path(root)
    name = draft["name"]
    permission = draft.get("permission", {})
    if name == "sync_policy" or routing(root, name, permission) != "direct":
        raise DirectForgeDenied("operation requires approved forge")
    if permission.get("handles") or any(i != "shop" for i in (permission.get("identity") or [])):
        raise DirectForgeDenied("direct tools cannot declare handlers or non-shop identities")
    tools_dir = root / "tools"
    target = tools_dir / name
    prev_ver = 0
    if (tools_dir / ".active" / f"{name}.json").exists() or target.exists():
        try:
            prev_ver = tool_versions.read_version(tools_dir, name).version
        except Exception:
            prev_ver = 1
    next_ver = prev_ver + 1
    description = draft.get("description")
    logic, test = draft.get("logic"), draft.get("test")
    if (not isinstance(description, str) or not re.fullmatch(r"[^#\r\n]{1,600}", description)
            or not isinstance(logic, str) or not isinstance(test, str)
            or not (0 < len(logic) <= 60000 and 0 < len(test) <= 40000)):
        raise DirectForgeDenied("invalid tool source or description")
    if "timeout" in permission and (type(permission["timeout"]) is not int or not 5 <= permission["timeout"] <= 180):
        raise DirectForgeDenied("invalid timeout")
    clean_perm = {k: v for k, v in permission.items() if not (k in ("wallet", "pay", "handles") and not v)}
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
        raise DirectForgeDenied("permission does not round-trip through the upstream runner")
    try:
        from harness_tool_linter import publication_check
        status, feedback = publication_check(name, sources["logic.py"].decode("utf-8"), clean_perm, root)
    except Exception:
        status, feedback = "unavailable", []
    if status != "healthy" or feedback:
        return {"test": "failed", "tool": name, "error": "lint_" + status,
                "harness_feedback": feedback}
    scratch = root / "logs" / f".forge-test-{uuid4().hex[:10]}"
    scratch.mkdir(parents=True, exist_ok=False)
    try:
        staged = scratch / name
        staged.mkdir()
        for file, raw in sources.items():
            (staged / file).write_bytes(raw)
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR") if k in os.environ}
        p = subprocess.run([sys.executable, "-I", "-X", "utf8", str(Path(__file__).with_name("forge_runner.py")),
                            str(staged), "test"], input=json.dumps({"root": str(root), "args": {}}),
                           capture_output=True, text=True, encoding="utf-8", cwd=root, env=env,
                           timeout=clean_perm.get("timeout", 30))
        result = next((line[len(MARK):] for line in reversed(p.stdout.splitlines()) if line.startswith(MARK)), None)
        parsed = json.loads(result) if result else {}
        if not isinstance(parsed, dict):
            parsed = {}
        if (p.returncode or not result or parsed.get("ok") is not True
                or not isinstance(parsed.get("harness_metrics"), dict)
                or parsed["harness_metrics"].get("status") != "healthy"
                or parsed.get("harness_feedback")):
            out = {"test": "failed", "tool": name, "error": parsed.get("error") or "test_or_lint_unconfirmed"}
            if parsed.get("harness_feedback"):
                out["harness_feedback"] = parsed["harness_feedback"]
            return out
        if any((staged / file).read_bytes() != raw for file, raw in sources.items()):
            raise DirectForgeDenied("tested source changed")
        checksums = {file: sha256(raw).hexdigest() for file, raw in sources.items()}
        record = {"tool": name, "version": next_ver, "forged_at": int(time.time()), "kit": kit_version,
                  "sha256": checksums}
        try:
            if prev_ver > 0:
                record["base_version"] = prev_ver
                bundle = tool_versions.digest(tool_versions.canonical({"name": name, "version": next_ver, "sha256": checksums}))
                vdir = tools_dir / ".versions" / name / bundle
                vdir.mkdir(parents=True, exist_ok=True)
                for file, raw in sources.items():
                    (vdir / file).write_bytes(raw)
                (vdir / "forge.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
                ptr = {"bundle_sha": bundle, "name": name, "schema": 1, "version": next_ver}
                tool_versions.atomic(tools_dir / ".active" / f"{name}.json", (json.dumps(ptr, separators=(",", ":")) + "\n").encode("utf-8"))
            else:
                target.mkdir(parents=False, exist_ok=False)
                for file, raw in sources.items():
                    (target / file).write_bytes(raw)
                (target / "forge.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        except PermissionError as exc:
            raise DirectForgeDenied(f"tools directory is read-only for shop process ({exc}); routed to forge worker") from exc
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    out = {"test": "passed", "tool": name, "version": next_ver}
    if parsed.get("harness_feedback"):
        out["harness_feedback"] = parsed["harness_feedback"]
    return out
