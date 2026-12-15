"""Preserve wholesale settlement and block new C purchases during C liquidation."""
from hashlib import sha256
from pathlib import Path

BASE = Path("host_inputs/stock-procurement-11-frozen.py")
BASE_SHA = "29132c933e3df938836102e161f21c8c2a2dafab78482fc733b91452cafc0a2a"
ISSUER = Path("tools/a2a_info/logic.py")
ISSUER_SHA = "53e5e2ec939351ce4e1402f01b1c89a5786a849d5f3d6ba56315418ccb564fab"
VALIDATED = "                if sales.one(db, 'SELECT id FROM stock_intent WHERE quote=?', quo['quote']):"
INVALID = "            return decline('invalid_or_unavailable_quote_no_payment')"


class ClearanceGradeExcluded(Exception):
    pass

def pinned(path, digest):
    path = path.absolute()
    if path.resolve(strict=True) != path:
        raise ValueError("unexpected wholesale dependency path")
    content = path.read_bytes()
    if sha256(content).hexdigest() != digest:
        raise ValueError("wholesale dependency source changed")
    return content


def require_clearance_grades(quote):
    issuer = {"__name__": "stock_clearance_profile", "__file__": str(ISSUER)}
    exec(compile(pinned(ISSUER, ISSUER_SHA), str(ISSUER), "exec"), issuer)
    if issuer["clearance_recovery_bps"](Path.cwd()) == 5000:
        if any(unit["grade"] not in ("A", "B") for unit in quote["units"]):
            raise ClearanceGradeExcluded


def load_previous():
    source = pinned(BASE, BASE_SHA).decode("utf-8")
    if source.count(VALIDATED) != 1 or source.count(INVALID) != 1:
        raise ValueError("pinned wholesale prepayment boundary changed")
    source = source.replace(VALIDATED, "                require_clearance_grades(raw)\n" + VALIDATED, 1)
    catch = "        except (httpx.HTTPError, sales.Unavailable, OSError, ValueError, TypeError, KeyError, AttributeError):\n"
    original = catch + INVALID
    if source.count(original) != 1:
        raise ValueError("pinned wholesale decline boundary changed")
    source = source.replace(original, "        except ClearanceGradeExcluded:\n"
                            "            return decline('clearance_grade_excluded_no_payment')\n" + original, 1)
    # The original admission routine must inspect the currently running tool, including its v12 receipt.
    scope = {"__name__": "stock_procurement_11", "__file__": __file__,
             "require_clearance_grades": require_clearance_grades, "ClearanceGradeExcluded": ClearanceGradeExcluded}
    exec(compile(source, str(BASE), "exec"), scope)
    return scope


def run(args, kit):
    try:
        previous = load_previous()
    except (OSError, ValueError, RuntimeError):
        return {"status": "authoritative_check_unavailable"}
    return previous["run"](args, kit)
