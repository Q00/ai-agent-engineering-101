# ONJONGIL: Validate direct forge declarations separately from the upstream runner.
"""Policy for Shop direct forge; does not run or register tool code."""
from hashlib import sha256
from pathlib import Path, PureWindowsPath
import re


PROTECTED_TOOLS = {"sales_handler", "supply_batch", "supply_stock", "refund_verified"}
INTERNAL_TOOLS = {"forge_tool", "read_tool", "reply", "write_note", "sleep"}
NO_WRITE = {"qa", "tools", ".kit", "logs", "agent.json", "policy.json", "notes.md", "reserved_units.json"}
PERMISSIONS = {"network", "write", "identity", "wallet", "pay", "pay_limit", "timeout", "handles", "exec"}
DIRECT_HOSTS = {"market.ourolabs.ai"}
NAME = re.compile(r"[a-z][a-z0-9_]{1,40}")
HEX = re.compile(r"[0-9a-f]{64}")
MANIFEST_ROW = re.compile(r"([0-9a-f]{64}) [ *](.+)")
MAX_QA_FILE = 32 * 1024 * 1024
MAX_QA_BYTES = 64 * 1024 * 1024


class DirectForgeDenied(ValueError):
    """A rejected tool request (as opposed to one sent for operator review)."""


def relative(path):
    """Reject Windows aliases, traversal, redirects and glob declarations."""
    if not isinstance(path, str):
        raise DirectForgeDenied("write path must be text")
    p = PureWindowsPath(path)
    parts = re.split(r"[/\\]", path)
    if (p.anchor or not parts or any(not s or s[-1] in ". " or s in (".", "..")
            or re.search(r'[:<>"|?*\x00-\x1f~]', s)
            or re.fullmatch(r"(?i)(?:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(?:\..*)?", s)
            for s in parts)):
        raise DirectForgeDenied("unsafe relative path")
    return parts


def safe_path(root, parts):
    root = Path(root).absolute()
    p = root.joinpath(*parts)
    if root.resolve(strict=True) != root or p.resolve() != p:
        raise DirectForgeDenied("redirected path")
    for node in (p, *p.parents):
        if node == root:
            break
        if node.is_symlink():
            raise DirectForgeDenied("linked path")
    return p


def routing(root, name, permission, previous=None):
    """Return direct, rules_qa or approval; structural/integrity errors are denied."""
    if not isinstance(name, str) or not NAME.fullmatch(name) or name in INTERNAL_TOOLS:
        raise DirectForgeDenied("invalid or reserved tool name")
    route = "approval" if name in PROTECTED_TOOLS else "direct"
    for p in (permission, previous) if previous is not None else (permission,):
        if not isinstance(p, dict) or p.keys() - PERMISSIONS or p.get("exec"):
            raise DirectForgeDenied("unknown permission or exec not allowed")
        for field in ("write", "handles", "wallet", "network", "identity"):
            if not isinstance(p.get(field, []), list) or not all(isinstance(v, str) for v in p.get(field, [])):
                raise DirectForgeDenied(f"invalid {field}")
        for raw in p.get("write", []):
            parts = relative(raw)
            safe_path(root, parts)
            branch = parts[0].casefold()
            if branch in NO_WRITE or branch.endswith((".pem", ".key", ".env")) or branch == ".env":
                raise DirectForgeDenied("protected write path")
            if branch == "rules" and route == "direct":
                route = "rules_qa"
        if p.get("wallet") or p.get("pay") or p.get("pay_limit") or any(
                h.strip().casefold() == "a2a" for h in p.get("handles", [])):
            route = "approval"
    if route != "approval" and any(host.casefold() not in DIRECT_HOSTS for host in permission.get("network", [])):
        # A host declaration cannot enforce read-only RPC methods.
        raise DirectForgeDenied("network host not approved for direct forge")
    return route


def checked_qa(root, pinned_manifest_sha):
    """Read exact, protected QA bytes for a future isolated launcher.

    The SHA of the manifest must come from a separate operator-controlled pin.
    Returns bytes, not paths to execute after checking mutable files.
    """
    if not isinstance(pinned_manifest_sha, str) or not HEX.fullmatch(pinned_manifest_sha):
        raise DirectForgeDenied("missing operator QA pin")
    folder = safe_path(root, ["qa", "sales_handler"])

    def read_limited(p, max_bytes):
        try:
            with p.open("rb") as f:
                raw = f.read(max_bytes + 1)
        except OSError as exc:
            raise DirectForgeDenied("QA unavailable") from exc
        if not raw or len(raw) > max_bytes:
            raise DirectForgeDenied("invalid QA artifact size")
        return raw

    manifest = read_limited(safe_path(root, ["qa", "sales_handler", "manifest.sha256"]), 32768)
    if sha256(manifest).hexdigest() != pinned_manifest_sha:
        raise DirectForgeDenied("QA manifest pin differs")
    result, seen, budget = {}, set(), MAX_QA_BYTES
    try:
        lines = manifest.decode("utf-8").splitlines()
    except UnicodeError as exc:
        raise DirectForgeDenied("invalid QA manifest encoding") from exc
    for line in lines:
        m = MANIFEST_ROW.fullmatch(line)
        if not m:
            raise DirectForgeDenied("invalid QA manifest entry")
        parts = relative(m[2])
        name = "/".join(parts)
        key = name.casefold()
        if key in seen or key == "manifest.sha256" or key.endswith((".pyc", ".pyd", ".dll")):
            raise DirectForgeDenied("duplicate or unsupported QA artifact")
        seen.add(key)
        data = read_limited(safe_path(folder, parts), min(MAX_QA_FILE, budget))
        if sha256(data).hexdigest() != m[1]:
            raise DirectForgeDenied("QA artifact hash differs")
        result[name] = data
        budget -= len(data)
    if "regress.py" not in result:
        raise DirectForgeDenied("QA entrypoint missing")
    return result
