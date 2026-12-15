# HOLD-MAINTENANCE hardening (4 known defects): source/approval/root binding, install_ready identity, closed handler, live card wrapper.
"""Hold-maintenance patch: freeze agent public surface during inventory intake.

Wraps agent_kit factories, Toolbox instances, Signer.do, and price_snapshot
functions so that the agent stays online but refuses all commerce while the
owner batch is processing new stock.  Never modifies Root source files.
"""
from __future__ import annotations

import copy
import functools
import hashlib
import json
import types
import weakref
from pathlib import Path
from typing import Any, Callable, Optional

HOLD_MAINTENANCE_INTERFACE = "hold-maintenance-install-v1"

_MAINTENANCE_DESCRIPTION = "신규 재고 매입 및 등록 작업 중입니다. 현재 판매·결제서를 제공하지 않습니다."

_JSONRPC_MAINTENANCE_ERROR = {
    "jsonrpc": "2.0",
    "error": {
        "code": -32000,
        "message": "Maintenance",
        "data": {"maintenance": True, "retry_after": None},
    },
}


class MaintenanceClosed(PermissionError):
    """Raised when a maintenance-held function is called."""
    pass


# ---------------------------------------------------------------------------
# 1) agent_app wrapper — live card rewrite + POST blocking
# ---------------------------------------------------------------------------

CARD_PATH = "/.well-known/agent-card.json"


def _json_response(status: int, obj: dict):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    return ({"type": "http.response.start", "status": status,
             "headers": [[b"content-type", b"application/json; charset=utf-8"],
                         [b"content-length", str(len(body)).encode()]]},
            {"type": "http.response.body", "body": body})


def _maintenance_card(raw: bytes, status: int) -> tuple:
    """Rewrite the ORIGINAL app's live card body. Unparseable/non-200 -> closed empty card, no invented identity."""
    try:
        card = json.loads(raw.decode("utf-8")) if status == 200 else None
    except (UnicodeDecodeError, ValueError):
        card = None
    if not isinstance(card, dict):
        return 503, {"products": [], "skills": [], "description": _MAINTENANCE_DESCRIPTION, "available": False}
    card["products"] = []
    card["skills"] = []
    card["description"] = _MAINTENANCE_DESCRIPTION
    card["available"] = False
    return 200, card


def _patch_agent_app(original_factory: Callable) -> Callable:
    """Wrap agent_app: GET card comes from the original app and is rewritten; every POST is 503 without
    reaching the original app (no JWT/handler/worker path runs)."""

    @functools.wraps(original_factory)
    def wrapped_factory(*args, **kw):
        app = original_factory(*args, **kw)

        async def maintenance_app(scope, receive, send):
            if scope.get("type") == "http":
                path = scope.get("path", "")
                method = scope.get("method", "GET")
                if method == "POST":
                    for m in _json_response(503, copy.deepcopy(_JSONRPC_MAINTENANCE_ERROR)):
                        await send(m)
                    return
                if path == CARD_PATH and method == "GET":
                    start, chunks = {}, []

                    async def capture(msg):
                        if msg.get("type") == "http.response.start":
                            start.update(msg)
                        elif msg.get("type") == "http.response.body":
                            chunks.append(msg.get("body", b""))
                    try:
                        await app(scope, receive, capture)
                        status = int(start.get("status", 0))
                    except Exception:
                        status = 0
                    code, card = _maintenance_card(b"".join(chunks), status)
                    for m in _json_response(code, card):
                        await send(m)
                    return
            await app(scope, receive, send)

        maintenance_app.original_app = app
        return maintenance_app

    return wrapped_factory


# ---------------------------------------------------------------------------
# 2) Toolbox.__init__ wrapper — instance-level method overrides
# ---------------------------------------------------------------------------

def _make_denied_method(name: str):
    """Return a method that raises MaintenanceClosed on call."""
    def denied(self, *a, **kw):
        ph = _phase_for(self) if name == "call" else None
        if ph is not None and a and a[0] == ph.SERVICE_TOOL_NAME:
            return ph.phase_call(*a, **kw)
        fp = _forum_for(self)
        if fp is not None and _forum_claims(name, a):
            return fp.dispatch(name, self, a, kw)
        raise MaintenanceClosed(f"Toolbox.{name} denied: maintenance hold active")
    denied.__name__ = name
    denied.__qualname__ = f"Toolbox.{name}"
    return denied


def _no_handler(self, kind=None):
    """Maintenance: no tool handler for any event kind (unless a verified parent sale phase is registered)."""
    ph = _phase_for(self)
    return ph.phase_handler(kind) if ph is not None else None


def _patch_toolbox_init(toolbox_cls: type) -> Callable:
    """Wrap Toolbox.__init__ to override run/call/forge/handler on each instance."""
    original_init = toolbox_cls.__init__

    @functools.wraps(original_init)
    def patched_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        # Instance-level overrides beat later class-level MRO rebinding
        for attr in ("run", "call", "forge"):
            object.__setattr__(self, attr, types.MethodType(_make_denied_method(attr), self))
        object.__setattr__(self, "handler", types.MethodType(_no_handler, self))
        _BOX_GUARDS.append((weakref.ref(self), {
            name: self.__dict__[name].__func__ for name in ("run", "call", "forge", "handler")
        }))

    return patched_init


# ---------------------------------------------------------------------------
# 3) Signer.do wrapper — reject sign/sign_jwt, pass pay
# ---------------------------------------------------------------------------

def _patch_signer_do(signer_cls: type) -> Callable:
    """Wrap Signer.do: reject sign/sign_jwt ops, pass pay unchanged."""
    original_do = signer_cls.do

    @functools.wraps(original_do)
    def patched_do(self, msg, *args, **kwargs):
        op = msg.get("op", "") if isinstance(msg, dict) else ""
        if op in ("sign", "sign_jwt"):
            raise MaintenanceClosed(f"Signer.do({op}) denied: maintenance hold active")
        return original_do(self, msg, *args, **kwargs)

    return patched_do


# ---------------------------------------------------------------------------
# 4) price_snapshot wrappers — served_inventory / propose
# ---------------------------------------------------------------------------

def _patch_served_inventory(original_fn: Callable) -> Callable:
    @functools.wraps(original_fn)
    def wrapper(raw, *a, **kw):
        raise MaintenanceClosed("served_inventory denied: maintenance hold active")
    return wrapper


def _patch_propose(original_fn: Callable) -> Callable:
    @functools.wraps(original_fn)
    def wrapper(root, b, ledger, inv, *a, **kw):
        raise MaintenanceClosed("propose denied: maintenance hold active")
    return wrapper


# ---------------------------------------------------------------------------
# 5) Install / verify / interface surface
# ---------------------------------------------------------------------------

CANDIDATE_FILE = Path(__file__).resolve()
HERE = CANDIDATE_FILE.parent if CANDIDATE_FILE.name == 'hold_maintenance.py' else CANDIDATE_FILE.parent.parent
OWNER_AMENDMENT = HERE / "PARENT_HOLD_OWNER_AMENDMENT.json"
OWNER_MESSAGE_ID = "1575912758547845241"
ACQUISITION_MODE = "hold_pending_registration"
APPROVAL_SCHEMA = "hold-maintenance-approval-v2"
REQUIRED_SOURCES = ("hold_maintenance.py", "owner_batch.py", "native_transport.py", "decision_transport_launch.py",
                    "batch_capture.py", "batch_cli.py", "parentbootstrap_helper.py")
_HEX = set("0123456789abcdef")

# Single install record: hashes + exact installed callables (identity-checked), never bare boolean flags.
_INSTALL: dict | None = None
_BOX_GUARDS = []


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _sha64(x) -> bool:
    return isinstance(x, str) and len(x) == 64 and set(x) <= _HEX


def source_hash() -> str:
    """SHA-256 of this module's own source."""
    return _sha256_file(CANDIDATE_FILE)   # candidate hash; actual hold_maintenance.py stays in REQUIRED_SOURCES


def _decision_manifest_sha() -> str:
    import decision_transport_launch as dt
    return dt.source_manifest_sha()


def _current_manifest() -> dict:
    return {rel: _sha256_file(HERE / rel) for rel in REQUIRED_SOURCES}


def make_approval(root: Path) -> dict:
    """Calculation helper: full current-schema template; only the parent flips parent_accepted to True."""
    return {
        "schema": APPROVAL_SCHEMA,
        "interface": HOLD_MAINTENANCE_INTERFACE,
        "parent_accepted": False,
        "root": str(Path(root).resolve()),
        "source_sha256": source_hash(),
        "owner_amendment_sha256": _sha256_file(OWNER_AMENDMENT),
        "owner_message_id": OWNER_MESSAGE_ID,
        "acquisition_mode": ACQUISITION_MODE,
        "source_manifest": _current_manifest(),
        "decision_source_manifest_sha256": _decision_manifest_sha(),
    }


def false_approval_template() -> dict:
    return make_approval(HERE)


def approval_problems(root: Path, approved_path: Path, approval) -> list:
    """Every check runs before the first patch. Empty list == acceptable."""
    if not isinstance(approval, dict):
        return ["approval_not_object"]
    p = []
    root_r = Path(root).resolve()
    if approval.get("parent_accepted") is not True:
        p.append("parent_accepted is not True")
    if approval.get("schema") != APPROVAL_SCHEMA or approval.get("interface") != HOLD_MAINTENANCE_INTERFACE:
        p.append("schema")
    if not isinstance(approval.get("root"), str) or approval["root"] != str(root_r):
        p.append("root")
    ap = Path(approved_path).resolve()
    if ap == root_r or root_r in ap.parents:
        p.append("approval_inside_root")
    s = approval.get("source_sha256")
    if not _sha64(s) or s != source_hash():
        p.append("source SHA mismatch")
    o = approval.get("owner_amendment_sha256")
    try:
        owner = json.loads(OWNER_AMENDMENT.read_bytes())
        owner_sha = _sha256_file(OWNER_AMENDMENT)
    except (OSError, ValueError):
        owner, owner_sha = {}, None
    if not _sha64(o) or o != owner_sha:
        p.append("owner_amendment")
    if approval.get("owner_message_id") != OWNER_MESSAGE_ID or owner.get("owner_message_id") != OWNER_MESSAGE_ID \
            or approval.get("acquisition_mode") != ACQUISITION_MODE \
            or owner.get("acquisition_mode") != ACQUISITION_MODE:
        p.append("owner_scope")
    m = approval.get("source_manifest")
    if not isinstance(m, dict) or not m or set(m) != set(REQUIRED_SOURCES):
        p.append("manifest mismatch: keys")
    else:
        for rel in REQUIRED_SOURCES:
            fp = (HERE / rel).resolve()
            if fp.parent != HERE or not fp.is_file():
                p.append(f"manifest mismatch: {rel} missing")
            elif not _sha64(m[rel]) or _sha256_file(fp) != m[rel]:
                p.append(f"manifest mismatch: {rel}")
    d = approval.get("decision_source_manifest_sha256")
    try:
        d_ok = _sha64(d) and d == _decision_manifest_sha()
    except Exception:
        d_ok = False
    if not d_ok:
        p.append("decision_source_manifest")
    return p


def _rollback(rec: dict) -> None:
    for obj, attr, orig in reversed(rec.get("originals", [])):
        setattr(obj, attr, orig)


def install(kit_module, root: Path, approved_path: Path) -> dict:
    """Validate the parent approval (all checks before the first patch), then patch the live kit objects.
    Any failure while patching rolls back every applied patch and reports installed False."""
    global _INSTALL
    approved_path = Path(approved_path)
    if _INSTALL is not None:
        return {"installed": False, "reason": "already installed"}
    if not approved_path.is_file():
        return {"installed": False, "reason": "approval file missing"}
    try:
        raw = approved_path.read_bytes()
        approval = json.loads(raw)
    except (OSError, ValueError) as exc:
        return {"installed": False, "reason": f"approval unreadable: {exc}"}
    problems = approval_problems(root, approved_path, approval)
    if problems:
        return {"installed": False, "reason": ",".join(problems)}
    rec = {"kit": kit_module, "root": str(Path(root).resolve()), "approval_path": str(approved_path.resolve()),
           "approval_sha256": hashlib.sha256(raw).hexdigest(), "source_sha256": approval["source_sha256"],
           "owner_amendment_sha256": approval["owner_amendment_sha256"],
           "source_manifest": dict(approval["source_manifest"]),
           "decision_source_manifest_sha256": approval["decision_source_manifest_sha256"],
           "originals": [], "refs": {}}
    try:
        import importlib
        ps = importlib.import_module("price_snapshot")
        targets = [(kit_module.Toolbox, "__init__", _patch_toolbox_init),
                   (kit_module.Signer, "do", _patch_signer_do),
                   (kit_module, "agent_app", lambda m: _patch_agent_app(m.agent_app)),
                   (ps, "served_inventory", lambda m: _patch_served_inventory(m.served_inventory)),
                   (ps, "propose", lambda m: _patch_propose(m.propose))]
        for obj, attr, make in targets:
            orig = obj.__dict__[attr] if isinstance(obj, type) else getattr(obj, attr)
            new = make(obj)
            rec["originals"].append((obj, attr, orig))
            setattr(obj, attr, new)
            rec["refs"][attr] = (obj, new)
    except Exception as exc:
        _rollback(rec)
        return {"installed": False, "reason": f"patch failed closed: {type(exc).__name__}: {exc}"}
    _INSTALL = rec
    return {"installed": True, "root": rec["root"], "source_sha256": rec["source_sha256"],
            "approval_sha256": rec["approval_sha256"], "owner_amendment_sha256": rec["owner_amendment_sha256"],
            "decision_source_manifest_sha256": rec["decision_source_manifest_sha256"],
            "installed_refs": {a: f"{getattr(o, '__name__', o)}.{a} -> {n.__module__}.{n.__qualname__}"
                               for a, (o, n) in rec["refs"].items()}}


def bootstrap_intact(root: Path) -> bool:
    """Pre-construction integrity ONLY. Never sale/sign readiness: no instance has been admitted here."""
    rec = _INSTALL
    try:
        if rec is None or str(Path(root).resolve()) != rec["root"]:
            return False
        if _sha256_file(Path(rec["approval_path"])) != rec["approval_sha256"] \
                or _sha256_file(OWNER_AMENDMENT) != rec["owner_amendment_sha256"] \
                or source_hash() != rec["source_sha256"] or _current_manifest() != rec["source_manifest"]:
            return False
        if set(rec["refs"]) != {"__init__", "do", "agent_app", "served_inventory", "propose"}:
            return False
        for attr, (obj, new) in rec["refs"].items():
            cur = obj.__dict__.get(attr) if isinstance(obj, type) else getattr(obj, attr, None)
            if cur is not new:
                return False
        kit = rec["kit"]
        toolbox_base, signer_base = rec["refs"]["__init__"][0], rec["refs"]["do"][0]
        if toolbox_base not in getattr(kit.Toolbox, "__mro__", ()) \
                or signer_base not in getattr(kit.Signer, "__mro__", ()):
            return False
        return True
    except Exception:
        return False


def install_ready(root: Path) -> bool:
    """Approved current install AND actual constructed instance guard identities (unchanged admission contract)."""
    if not bootstrap_intact(root):
        return False
    rec = _INSTALL
    try:
        kit = rec['kit']
        toolbox_base = rec['refs']['__init__'][0]
        # Normal startup replaces aliases with reviewed subclasses, not the original SDK objects.
        # The final instance must retain our overrides even through the complete subclass MRO.
        checked = False
        for reference, methods in _BOX_GUARDS:
            box = reference()
            if box is None or Path(getattr(box, "root", "")).resolve() != Path(root).resolve():
                continue
            if toolbox_base not in type(box).__mro__:
                continue
            if any(getattr(box.__dict__.get(name), "__func__", None) is not fn
                   for name, fn in methods.items()):
                return False
            checked = True
        return checked or kit.Toolbox is toolbox_base
    except Exception:
        return False


def resolve_sdk_signer(signer):
    """Return the original SDK class pointer, never a current module alias or claimed class name."""
    rec = _INSTALL
    if rec is None or not install_ready(Path(rec["root"])):
        raise MaintenanceClosed("maintenance installation is not verified")
    base = rec["refs"]["do"][0]
    import inspect
    if base not in type(signer).__mro__ or base.__module__ != "agent_kit" \
            or Path(inspect.getfile(base)).resolve() != Path(rec["kit"].__file__).resolve():
        raise MaintenanceClosed("signer is not derived from the original SDK class")
    return base


def verify_hold_install(con, root: Path) -> dict:
    """Exactly three booleans, each derived from actual checks on the live install (and the same DB)."""
    ready = install_ready(root)
    try:
        import owner_batch as ob
        held = con is not None and ob.hold_installed(con) is True
    except Exception:
        held = False
    refs = (_INSTALL or {}).get("refs", {})
    return {"verified": bool(ready and held),
            "signing_excluded": bool(ready and "do" in refs and "__init__" in refs),
            "publication_excluded": bool(ready and {"agent_app", "served_inventory", "propose"} <= set(refs))}


# ---------------------------------------------------------------------------
# Official extension mode (candidate): verified private sale phase registry.
# Nothing is rebound; _BOX_GUARDS funcs and rec["refs"] stay exact. A phase is admitted only for an instance
# in _BOX_GUARDS, by a runtime of the exact sale_service.SaleRuntime class whose own Parent HMAC / root / wallet /
# URL / source / generation readback (is_open) passes, and whose selected unit is NOT in batch_hold_receipts.
# ---------------------------------------------------------------------------
_PHASES: dict = {}
SALE_SERVICE_FILE = HERE / 'SALE_NATIVE_OPUS_20261201' / 'sale_service.py'
DB_REL = ".kit/recurring_trade_100_v1.sqlite3"


def _sale_runtime_cls():
    import sys
    m = sys.modules.get("sale_service")
    if m is None or Path(getattr(m, "__file__", "")).resolve() != SALE_SERVICE_FILE:
        return None
    return getattr(m, "SaleRuntime", None)


def legacy_unit_held(root, unit) -> bool:
    """Read-only: selected unit present in batch_hold_receipts -> True. Unreadable DB -> True (fail closed)."""
    import sqlite3
    db = Path(root) / DB_REL
    if not db.is_file():
        return True
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            if not con.execute("select 1 from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone():
                return True
            n = con.execute("select count(*) from batch_hold_receipts where instr(cast(cert as text), ?) > 0 "
                            "or instr(cast(facts as text), ?) > 0", (unit, unit)).fetchone()[0]
            return n > 0
        finally:
            con.close()
    except Exception:
        return True


# ROLLING_SALE_20261202 (owner chat 2026-12-02): a Parent-HMAC v2 activation lists offers. A 'held' offer is the
# separate registration of a unit bought in hold_pending_registration mode (it MUST be in batch_hold_receipts); every
# other offer must NOT be held. v1 activations keep the original single-unit rule. Unreadable ledger => refuse.
V2_SCHEMA = "sale-service-activation-v2"


def held_state(root, unit):
    """True / False, or None when the ledger cannot be read (callers fail closed)."""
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
    """True when the runtime's activation would sell a held unit without registration (or is unreadable)."""
    a = getattr(rt, "activation", None) or {}
    if a.get("schema") != V2_SCHEMA:
        return not isinstance(a.get("unit"), str) or legacy_unit_held(rt.root, a["unit"])
    offers = a.get("offers")
    if not isinstance(offers, list):
        return True                                  # [] = nothing offered: no held-unit violation possible
    for o in offers:
        s = held_state(rt.root, o.get("unit") if isinstance(o, dict) else None)
        if s is None or s != (o.get("kind") == "held"):
            return True
    return False


def _guarded(box) -> bool:
    for reference, methods in _BOX_GUARDS:
        if reference() is box:
            return all(getattr(box.__dict__.get(n), "__func__", None) is fn for n, fn in methods.items())
    return False


def register_phase(box, runtime) -> list:
    """Returns problems ([] == registered). No callables are accepted; only the verified runtime object."""
    cls = _sale_runtime_cls()
    if _INSTALL is None or not install_ready(getattr(runtime, "root", "")):
        return ["hold_not_ready"]
    if cls is None or type(runtime) is not cls or runtime.box is not box or not _guarded(box):
        return ["phase_runtime_unverified"]
    if phase_unit_problem(runtime):
        return ["selected_unit_held"]
    if not runtime.is_open():
        return ["phase_authority_closed"]
    _PHASES[id(box)] = (weakref.ref(box), runtime)
    return []


def unregister_phase(box) -> None:
    _PHASES.pop(id(box), None)


def _phase_for(box):
    e = _PHASES.get(id(box))
    if e is None or e[0]() is not box:
        return None
    rt = e[1]
    try:
        if _INSTALL is None or not install_ready(rt.root) or not _guarded(box) \
                or phase_unit_problem(rt) or not rt.is_open():
            return None
    except Exception:
        return None
    return rt


def original_sdk_do():
    """Exact original SDK Signer.do pointer captured by install() in rec['originals'] (not a class alias lookup)."""
    rec = _INSTALL
    if rec is None:
        return None
    # The live bootstrap legitimately replaces kit.Signer with reviewed subclasses.
    # Use the original class pointer sealed by install(), never the mutable alias.
    base = (rec.get('refs', {}).get('do') or (None, None))[0]
    for obj, attr, orig in rec['originals']:
        if obj is base and attr == "do":
            return orig
    return None


# ---------------------------------------------------------------------------
# 7) User-approved forum phase (2026-12-01): ONE gated forge + pinned run of exactly FORUM_TOOL, nothing else.
# Same seam as the sale phase: guard functions/_BOX_GUARDS/rec["refs"] stay exact. Registered only for the duration
# of one owner RPC by the fixed FORUM_FORGE_KLEENEX_20261201/forum_rpc.py, with a phase object of the exact class from
# FORUM_PHASE_FILE. The phase itself enforces the one-forge gate, the Parent logic pin and an open sale phase.
# ---------------------------------------------------------------------------
_FORUM: dict = {}
FORUM_TOOL = "forum_kleenex_announce"
FORUM_PHASE_FILE = HERE.parent / "FORUM_FORGE_KLEENEX_20261201" / "forum_phase.py"


def _forum_phase_cls():
    import sys
    m = sys.modules.get("forum_phase")
    if m is None or Path(getattr(m, "__file__", "")).resolve() != FORUM_PHASE_FILE.resolve():
        return None
    return getattr(m, "ForumPhase", None)


def _forum_claims(name, a) -> bool:
    if not a:
        return False
    if name == "forge":
        return isinstance(a[0], dict) and str(a[0].get("name", "")).strip() == FORUM_TOOL
    return name in ("run", "call") and a[0] == FORUM_TOOL


def register_forum_phase(box, phase) -> list:
    cls = _forum_phase_cls()
    if _INSTALL is None or not install_ready(getattr(box, "root", "")):
        return ["hold_not_ready"]
    if cls is None or type(phase) is not cls or getattr(phase, "box", None) is not box or not _guarded(box):
        return ["forum_phase_unverified"]
    _FORUM[id(box)] = (weakref.ref(box), phase)
    return []


def unregister_forum_phase(box) -> None:
    _FORUM.pop(id(box), None)


def _forum_for(box):
    e = _FORUM.get(id(box))
    if e is None or e[0]() is not box:
        return None
    try:
        if _INSTALL is None or not install_ready(box.root) or not _guarded(box):
            return None
    except Exception:
        return None
    return e[1]


def sale_phase_open(box) -> bool:
    return _phase_for(box) is not None
