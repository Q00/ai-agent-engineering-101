"""Check the installed forge artifacts against the kit and the local Shop adapters."""

import ast
from hashlib import sha256
from importlib import import_module
import inspect
import json


# These operations call prepare_store(), which opens the same SQLite database.
STORE_USERS = {"availability_a2a", "customer_followup", "sell_campaign", "update_public_card", "wholesale_ops", "forum_ops"}
MARKET_USERS = {"availability_a2a", "sell_campaign", "update_public_card", "wholesale_ops", "forum_ops"}


def check_local_calls(tree):
    helpers = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("shop."):
            module = import_module(node.module)
            for alias in node.names:
                helpers[alias.asname or alias.name] = getattr(module, alias.name)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        helper = helpers.get(node.func.id)
        if not callable(helper) or any(isinstance(arg, ast.Starred) for arg in node.args):
            continue
        if all(keyword.arg is not None for keyword in node.keywords):
            try:
                inspect.signature(helper).bind(*([None] * len(node.args)), **{kw.arg: None for kw in node.keywords})
            except TypeError as error:
                raise ValueError(f"{node.func.id} argument mismatch: {error}") from error


def inspect_tools(root, parse_permission):
    reports, handlers = {}, []
    for path in sorted((root / "tools").glob("*")):
        if not path.is_dir() or path.name.startswith((".", "__")):
            continue
        issues = reports[path.name] = []
        try:
            record = json.loads((path / "forge.json").read_bytes())
            for filename in ("permission.yml", "logic.py", "test.py"):
                if sha256((path / filename).read_bytes()).hexdigest() != record["sha256"][filename]:
                    issues.append(f"{filename} differs from forge record")
            spec = parse_permission((path / "permission.yml").read_text(encoding="utf-8"))
            if (spec["name"], spec["version"]) != (path.name, record["version"]) or record["tool"] != path.name:
                issues.append("forge identity or version mismatch")
            permission = spec.get("permission") or {}
            writes = set(permission.get("write") or [])
            if path.name in STORE_USERS and ".runtime/negotiation" not in writes:
                issues.append("missing negotiated-order database write path")
            if path.name in MARKET_USERS:
                if "shop" not in (permission.get("identity") or []) or "market.ourolabs.ai" not in (permission.get("network") or []):
                    issues.append("missing Shop identity or market access")
            wallet = {"availability_a2a": "sign_jwt", "wholesale_ops": "pay"}.get(path.name)
            if wallet and wallet not in (permission.get("wallet") or []):
                issues.append(f"missing wallet operation {wallet}")
            if path.name == "update_public_card" and "card.json" not in writes:
                issues.append("missing card.json write path")
            if "a2a" in (permission.get("handles") or []):
                handlers.append(path.name)
            tree = ast.parse((path / "logic.py").read_bytes())
            check_local_calls(tree)
        except (OSError, ValueError, SyntaxError, KeyError, TypeError, ImportError, AttributeError) as error:
            issues.append(f"{type(error).__name__}: {error}")
    missing = (STORE_USERS | {"forum_ops"}) - reports.keys()
    for name in sorted(missing):
        reports[name] = ["required Shop operation is not registered"]
    if handlers != ["availability_a2a"]:
        reports["availability_a2a"].append(f"unexpected A2A handlers: {handlers}")
    return reports
