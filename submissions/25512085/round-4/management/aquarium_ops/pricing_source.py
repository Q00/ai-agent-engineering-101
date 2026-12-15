"""Build the projections from the exact installed pricing rules. No issuer or signing code."""
import ast
import hashlib

SOURCE = "819c0abe74debbda6067b048e9f9ef361e347c9dacf5672136f958ef11484280"
ONLY = {"_hours_left", "_clean_reservations", "_highest_grade_costs",
        "_with_grade_cost", "_reg_disc", "_mavg_cost", "_baseline_compute_price", "_compute_price"}


def build(raw):
    if hashlib.sha256(raw).hexdigest() != SOURCE:
        raise ValueError("sales price source changed")
    nodes = [n for n in ast.parse(raw).body if isinstance(n, ast.FunctionDef) and n.name in ONLY]
    if {n.name for n in nodes} != ONLY:
        raise ValueError("price contract")
    header = '''import contextvars, json, math, time
_REG_BUYER = contextvars.ContextVar("regular", default=0)
_MAVG_CACHE = [0, {}]
def bind(root):
    global ROOT
    ROOT = root
    _MAVG_CACHE[0] = 0
def _read_json(path, default):
    try:
        return json.loads((ROOT/path).read_bytes())
    except (OSError, ValueError):
        return default
'''
    return header + f"SOURCE={SOURCE!r}\n" + "\n\n".join(map(ast.unparse, nodes)) + "\n"
