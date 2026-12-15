"""Use the genuine clearance issuer with unchanged typed checkout mechanics."""
from hashlib import sha256
from pathlib import Path
from types import ModuleType


BASE = Path("codex-r4/conditional-checkout-8-frozen.py")
BASE_SHA = "ea80967bbd83668a54551f285cb69d39c40ea88790e683782b8712f7e706b976"
ISSUER = Path("tools/a2a_info/logic.py")
ISSUER_SHA = "98fb7818f9f6013bf5d5ef42b520544c96d20ab77e528757e33cb7d9a6902215"


def load_issuer(mechanics):
    path = ISSUER.absolute()
    module, = mechanics.load_sources([("conditional_a2a15", path, mechanics.pinned_bytes(path, ISSUER_SHA))])
    issuer = ModuleType("conditional_original_issuer")
    vars(issuer).update(module.load_dispatcher())
    return issuer


def load_mechanics():
    path = BASE.absolute()
    if path.resolve(strict=True) != path:
        raise ValueError("unexpected typed checkout archive path")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != BASE_SHA:
        raise ValueError("typed checkout archive changed")
    namespace = {"__name__": "conditional_typed_v8", "__file__": str(path)}
    exec(compile(raw, str(path), "exec"), namespace)
    namespace["load_issuer"] = load_issuer
    return namespace


TYPED = load_mechanics()

def run(args, kit):
    return TYPED["run"](args, kit)
