"""Pinned deploy helper for the December 14 board. Does not control any services."""
import hashlib
import json
from pathlib import Path
import sys

from release import R, P, K, W, A, change, install, source, write_once

V = R/"metrics-1214"
MODULES = {"harness_outcomes.py": None, "harness_tool_linter.py": "93cfecf7c9b4f8c7",
           "harness_tool_router.py": "1f1e00f80c6633e4"}


def build():
    # Preserve all site-local Gonari settings. Only the two schema additions are shared.
    worker = W/"gonari_worker.py"
    worker_pin = "41cb5a62e85d5129"
    text = source(worker, worker_pin)
    text = change(text, '            "transitions": trans["transitions"][:8],',
                  '            "transitions": trans["transitions"][:8],\n'
                  '            "transition_window": trans.get("window", {}),')
    anchor = '            "linter": {"total": lint["total_tools"], "needs_refactor": lint["needs_refactor_count"],'
    text = change(text, anchor, anchor + '''
                       "runtime": {r["tool"].split("@")[0]: r["metrics"] for r in lint["reports"]
                                   if "metrics" in r and r["tool"].split("@")[0] in
                                   ("sales_handler", "supply_batch", "shop_inventory")},''')
    return ([(K/name, (V/name).read_bytes(), pin) for name,pin in MODULES.items()] +
            [(worker, text.encode(), worker_pin),
             (A/"staff-chat/index.html", (V/"staff.html").read_bytes(), "7d0ca59c6e5a2d83")])


def check_rows(row):
    assert row["measured"] == row["ok"] + row["fail"]
    assert row["fail"] == sum(row[k] for k in ("business_error", "transport_error", "runtime_error"))
    assert row["calls"] == sum(row[k] for k in ("measured", "unknown", "policy_blocked", "rate_limited", "uncertain"))
    rate = round(100*row["ok"]/row["measured"], 1) if row["measured"] else None
    assert row["success_rate"] == rate


def check_modules(folder):
    sys.path.insert(0, str(folder))
    import harness_outcomes as shared
    import harness_tool_linter as lint
    import harness_tool_router as router
    for mod in (shared,lint,router):
        assert Path(mod.__file__).parent.resolve() == folder.resolve()
    assert lint.result_counts is shared.result_counts and router.classify is shared.classify
    stats = router.analyze_transitions(P/"logs/react.jsonl")
    for row in [*stats["transitions"], *stats["tool_stats"].values()]:
        check_rows(row)
    results = lint.lint_all_tools(P, stats["tool_stats"])
    for report in results["reports"]:
        if report.get("metrics"):
            check_rows(report["metrics"])
    assert router.select_top_k("재고", list(stats["tool_stats"]), stats, last_tool="sales_handler")
    print("PASS same classifier, transition and linter totals, ranking", stats["window"]["lines"], results["total_tools"])
    print("supply_batch",stats["tool_stats"].get("supply_batch"))
    print("sales_handler to supply_batch",next((r for r in stats["transitions"]
                                              if r["flow"]=="sales_handler -> supply_batch"),None))


def deploy(apply=False):
    targets = build()
    before = P.parent/"home/miniapp-url.txt"
    identity = hashlib.sha256(before.read_bytes()).hexdigest()
    pid = json.loads((P/"logs/mind-liveness.json").read_bytes())["pid"]
    assert identity.startswith("9d6c39e37fe2f103") and pid==15028
    for dest,blob,pin in targets:
        install(dest,blob,pin)
    check_modules(V)
    if apply:
        manifest = {str(dest):hashlib.sha256(blob).hexdigest() for dest,blob,_ in targets}
        manifest.update(shop_pid=pid, url_digest=identity, url_mtime=before.stat().st_mtime_ns)
        write_once(V/"deployed.json",json.dumps(manifest,sort_keys=True).encode())
        for dest,blob,pin in targets:
            install(dest,blob,pin,apply=True)
        assert all(dest.read_bytes()==blob for dest,blob,_ in targets)
