"""Decide whether to reuse, repair or request an officially forged tool."""

from dataclasses import asdict, dataclass
import hashlib

from .store import json_text


@dataclass(frozen=True)
class Contract:
    operation: str
    input_version: str
    output_version: str
    semantic_version: str
    network_hosts: tuple[str, ...] = ()
    write_targets: tuple[str, ...] = ()
    identities: tuple[str, ...] = ()
    wallet_ops: tuple[str, ...] = ()
    pay_limit: int = 0
    handles: tuple[str, ...] = ()
    exec_enabled: bool = False
    timeout_seconds: int = 5

    def fingerprint(self):
        data = asdict(self)
        for key, value in data.items():
            if isinstance(value, tuple):
                data[key] = sorted(set(value))
        return hashlib.sha256(json_text(data).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    version: int
    contract: Contract
    loaded: bool


@dataclass(frozen=True)
class ToolPlan:
    action: str
    name: str
    fingerprint: str
    reason: str


def decide_tool(required, registry, *, incident_reproduced=False, protected_period=False,
                blocking_essential=False):
    """Registry records must be derived from the official loader and tool IO."""
    expected = required.fingerprint()
    installed = tuple(registry)
    candidates = [tool for tool in installed if tool.contract.operation == required.operation]
    if "a2a" in required.handles:
        handlers = [tool for tool in installed if tool.loaded and "a2a" in tool.contract.handles]
        if len(handlers) > 1 or (handlers and handlers[0] not in candidates):
            return ToolPlan("review", "", expected, "existing_a2a_handler_conflict")
    exact = [tool for tool in candidates if tool.loaded and tool.contract.fingerprint() == expected]
    best = max(exact or candidates, key=lambda x: (x.loaded, x.version, x.name), default=None)
    name = best.name if best else required.operation
    if exact and not incident_reproduced:
        return ToolPlan("reuse", name, expected, "verified_compatible_tool")
    if protected_period and not (blocking_essential and not exact):
        return ToolPlan("defer", name, expected, "transaction_or_restock_priority")
    if best:
        return ToolPlan("repair", name, expected, "repair_under_existing_tool_name")
    return ToolPlan("forge", name, expected, "missing_capability")
