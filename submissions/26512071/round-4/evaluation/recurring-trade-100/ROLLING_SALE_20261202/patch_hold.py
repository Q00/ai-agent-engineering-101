import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from patchlib import patch

patch(Path(__file__).resolve().parent / 'staged' / 'candidate_hold_maintenance.py', [
("""def _guarded(box) -> bool:""",
 """# ROLLING_SALE_20261202 (owner chat 2026-12-02): a Parent-HMAC v2 activation lists offers. A 'held' offer is the
# separate registration of a unit bought in hold_pending_registration mode (it MUST be in batch_hold_receipts); every
# other offer must NOT be held. v1 activations keep the original single-unit rule. Unreadable ledger => refuse.
V2_SCHEMA = "sale-service-activation-v2"


def held_state(root, unit):
    \"\"\"True / False, or None when the ledger cannot be read (callers fail closed).\"\"\"
    import sqlite3
    db = Path(root) / DB_REL
    if not db.is_file() or not isinstance(unit, str) or not unit:
        return None
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            if not con.execute("select 1 from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone():
                return None
            n = con.execute("select count(*) from batch_hold_receipts where instr(cast(cert as text), ?) > 0 "
                            "or instr(cast(facts as text), ?) > 0", (unit, unit)).fetchone()[0]
            return n > 0
        finally:
            con.close()
    except Exception:
        return None


def phase_unit_problem(rt) -> bool:
    \"\"\"True when the runtime's activation would sell a held unit without registration (or is unreadable).\"\"\"
    a = getattr(rt, "activation", None) or {}
    if a.get("schema") != V2_SCHEMA:
        return not isinstance(a.get("unit"), str) or legacy_unit_held(rt.root, a["unit"])
    offers = a.get("offers")
    if not isinstance(offers, list) or not offers:
        return True
    for o in offers:
        s = held_state(rt.root, o.get("unit") if isinstance(o, dict) else None)
        if s is None or s != (o.get("kind") == "held"):
            return True
    return False


def _guarded(box) -> bool:"""),
("""    a = runtime.activation or {}
    if not isinstance(a.get("unit"), str) or legacy_unit_held(runtime.root, a["unit"]):
        return ["selected_unit_held"]""",
 """    if phase_unit_problem(runtime):
        return ["selected_unit_held"]"""),
("""                or legacy_unit_held(rt.root, (rt.activation or {}).get("unit")) or not rt.is_open():""",
 """                or phase_unit_problem(rt) or not rt.is_open():"""),
])
