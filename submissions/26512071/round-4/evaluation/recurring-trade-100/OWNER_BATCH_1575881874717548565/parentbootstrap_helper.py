"""Bootstrap helper: install hold_maintenance patches BEFORE decision_transport runs.

Usage (from parent launch, same process, before dt.run):
    from parentbootstrap_helper import bootstrap_hold
    bootstrap_hold(root, approval_path)

This imports the actual SDK kit, calls hold_maintenance.install, then returns.
Normal SDK activation via dt.run proceeds afterward.  No token extraction,
no new join, no actor/tunnel stop/start.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def bootstrap_hold(root: Path, approval_path: Path | None = None) -> dict:
    """Install hold-maintenance patches onto the SDK kit module.

    Must be called exactly once, before decision_transport_launch.run().
    Returns the install() result dict.
    """
    if approval_path is None:
        approval_path = HERE / "HOLD_MAINTENANCE_APPROVAL_FALSE.json"

    # Ensure BATCH is on sys.path so hold_maintenance is importable
    batch_str = str(HERE)
    if batch_str not in sys.path:
        sys.path.insert(0, batch_str)

    # Import actual SDK kit
    # price_snapshot lives at the round-4 submission root (HERE.parents[2]); install fails closed without it
    if str(HERE.parents[2]) not in sys.path:
        sys.path.append(str(HERE.parents[2]))
    scripts_round4 = str(root.parents[2] / "scripts" / "round4")
    if scripts_round4 not in sys.path:
        sys.path.insert(0, scripts_round4)

    import agent_kit
    import hold_maintenance

    result = hold_maintenance.install(agent_kit, root, approval_path)
    return result
