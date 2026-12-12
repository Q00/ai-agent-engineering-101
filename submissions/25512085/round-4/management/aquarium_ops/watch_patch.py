from release import W, R, source, between, install

PIN = "056cef62da6112c2b01a41abdf50bbb86b00547fbd44606ebac96a48aba8a4e1"
GUARD = '''
def reconcile_expired_supply_pending():
    import importlib.util
    import hashlib
    folder = Path(__file__).resolve().parents[1] / 'onj-release-1213'
    spec = importlib.util.spec_from_file_location("supply_guard", folder / "supply_guard.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    status = guard.maintain(PROJ, folder / "archive", apply=True)
    now = int(time.time())
    if status["rotated"]:
        log("verified supply journal rotation " + status["sha256"][:16])
    if status["pending"] and now - getattr(reconcile_expired_supply_pending, "last", 0) >= 1800:
        log("supply requires ledger reconciliation, pending=" + str(status["pending"]))
        reconcile_expired_supply_pending.last = now
    # No time-based 'confirmed' writes. Only a verified settlement resolves pending.


'''


def deploy(apply=False):
    p = W / "ops_watchdog.py"
    text = between(source(p, PIN), "def reconcile_expired_supply_pending():", "def main():", GUARD)
    if "from pathlib import Path" not in text:
        raise ValueError("missing Path")
    install(p, text, PIN, apply=apply)
