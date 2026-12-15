"""Verify the specific stock tool authorized for a larger wholesale wire."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

TOOL = "stock_procurement"
FILES = {"logic.py", "test.py", "permission.yml", "forge.json"}
SHA256 = re.compile(r"[a-f0-9]{64}")
PERMISSION = {
    "network": ["market.ourolabs.ai", "rpc-testnet.maroo.io"],
    "write": ["state/r4-benefits"],
    "identity": ["shop"],
    "wallet": ["pay"],
    "pay_limit": 2_000_000,
    "timeout": 155,
}


def _read(path, cap, *, approval=False):
    if path.resolve(strict=True) != path:
        raise ValueError("stock approval path changed")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                or info.st_mode & 0o022 or approval and stat.S_IMODE(info.st_mode) != 0o400
                or not 0 < info.st_size <= cap):
            raise ValueError("stock approval file not protected")
        content = stream.read(cap + 1)
        after = os.fstat(stream.fileno())
        if (len(content) != info.st_size or (after.st_mtime_ns, after.st_ctime_ns)
                != (info.st_mtime_ns, info.st_ctime_ns)):
            raise ValueError("stock approval changed during read")
        return content


def verify_stock_liquidity(root, tool, parse_permission):
    root = Path(root)
    folder = root / "tools" / TOOL
    if Path(tool["dir"]) != folder:
        raise ValueError("unexpected stock tool directory")
    approval = json.loads(_read(root / "host_inputs/stock-liquidity-admission.json", 8192, approval=True))
    if (not isinstance(approval, dict) or set(approval) != {"schema", "tool", "version", "files"}
            or approval["schema"] != "r4-stock-liquidity-admission.v1" or approval["tool"] != TOOL
            or type(approval["version"]) is not int or approval["version"] < 10
            or not isinstance(approval["files"], dict) or set(approval["files"]) != FILES
            or any(not isinstance(pin, str) or not SHA256.fullmatch(pin) for pin in approval["files"].values())):
        raise ValueError("invalid stock approval")
    files = {name: _read(folder / name, 2 * 1024 * 1024) for name in FILES}
    pins = {name: sha256(content).hexdigest() for name, content in files.items()}
    if pins != approval["files"]:
        raise ValueError("stock source changed")
    forge = json.loads(files["forge.json"])
    if (forge.get("tool") != TOOL or forge.get("version") != approval["version"]
            or forge.get("sha256") != {name: pins[name] for name in FILES - {"forge.json"}}):
        raise ValueError("stock forge receipt mismatch")
    current = parse_permission(files["permission.yml"].decode("utf-8"))
    permission = current.get("permission")
    if not isinstance(permission, dict) or set(permission) != set(PERMISSION):
        raise ValueError("unexpected stock capabilities")
    for key, expected in PERMISSION.items():
        value = permission[key]
        if isinstance(expected, list):
            if not isinstance(value, list) or sorted(value) != sorted(expected):
                raise ValueError("unexpected stock capabilities")
        elif type(value) is not int or value != expected:
            raise ValueError("unexpected stock capabilities")
    if current.get("version") != approval["version"]:
        raise ValueError("stock permission metadata version mismatch")
    return True
