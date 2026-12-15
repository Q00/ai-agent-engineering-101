"""One-shot generator: candidate_hold_maintenance.py (clone of ../hold_maintenance.py + official extension) and the
minimal sale_service.py extension mode. Original ../hold_maintenance.py is only READ."""
from pathlib import Path
D = Path(__file__).resolve().parents[2]
s = (D.parent / 'hold_maintenance.py').read_text(encoding='utf-8')


def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)


rep('HERE = Path(__file__).resolve().parent\n',
    'HERE = Path(__file__).resolve().parent.parent   # candidate lives in SALE_NATIVE_OPUS_20261201; sources/owner stay in HOLD dir\n'
    'CANDIDATE_FILE = Path(__file__).resolve()\n')
rep('return _sha256_file(HERE / "hold_maintenance.py")',
    'return _sha256_file(CANDIDATE_FILE)   # candidate hash; actual hold_maintenance.py stays in REQUIRED_SOURCES')
rep('''    def denied(self, *a, **kw):
        raise''', '''    def denied(self, *a, **kw):
        ph = _phase_for(self) if name == "call" else None
        if ph is not None and a and a[0] == ph.SERVICE_TOOL_NAME:
            return ph.phase_call(*a, **kw)
        raise''')
rep('''    """Maintenance: no tool handler for any event kind."""
    return None''', '''    """Maintenance: no tool handler for any event kind (unless a verified parent sale phase is registered)."""
    ph = _phase_for(self)
    return ph.phase_handler(kind) if ph is not None else None''')
s += '''

# ---------------------------------------------------------------------------
# Official extension mode (candidate): verified private sale phase registry.
# Nothing is rebound; _BOX_GUARDS funcs and rec["refs"] stay exact. A phase is admitted only for an instance
# in _BOX_GUARDS, by a runtime of the exact sale_service.SaleRuntime class whose own Parent HMAC / root / wallet /
# URL / source / generation readback (is_open) passes, and whose selected unit is NOT in batch_hold_receipts.
# ---------------------------------------------------------------------------
_PHASES: dict = {}
SALE_SERVICE_FILE = CANDIDATE_FILE.parent / "sale_service.py"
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
        return False
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            if not con.execute("select 1 from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone():
                return False
            n = con.execute("select count(*) from batch_hold_receipts where instr(cast(cert as text), ?) > 0 "
                            "or instr(cast(facts as text), ?) > 0", (unit, unit)).fetchone()[0]
            return n > 0
        finally:
            con.close()
    except Exception:
        return True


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
    a = runtime.activation or {}
    if not isinstance(a.get("unit"), str) or legacy_unit_held(runtime.root, a["unit"]):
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
        if _INSTALL is None or not install_ready(rt.root) or not _guarded(box) \\
                or legacy_unit_held(rt.root, (rt.activation or {}).get("unit")) or not rt.is_open():
            return None
    except Exception:
        return None
    return rt


def original_sdk_do():
    """Exact original SDK Signer.do pointer captured by install() in rec['originals'] (not a class alias lookup)."""
    rec = _INSTALL
    if rec is None:
        return None
    kit = rec["kit"]
    for obj, attr, orig in rec["originals"]:
        if obj is kit.Signer and attr == "do":
            return orig
    return None
'''
(D / 'candidate_hold_maintenance.py').write_text(s, encoding='utf-8')

p = D / 'sale_service.py'
t = p.read_text(encoding='utf-8')


def r2(a, b):
    global t
    assert t.count(a) == 1, a
    t = t.replace(a, b)


r2('''    class HoldBridge(hold_signer):
        def do(self, req):''', '''    class HoldBridge(hold_signer):
        def do(self, req):
            ext = getattr(runtime_ref.get('rt'), 'hold_ext', None)''')
r2('''                return sdk_signer.do(self, req)''', '''                if ext is not None:      # extension mode: exact original SDK do captured by the actual install
                    orig = ext.original_sdk_do()
                    if orig is None or not ext.install_ready(rt.root) or ext._phase_for(rt.box) is not rt:
                        return super().do(req)
                    return orig(self, req)
                return sdk_signer.do(self, req)''')
r2('''                 poll=0.2, authority_key=None):''', '''                 poll=0.2, authority_key=None, hold_ext=None):''')
r2('''        self.activation = None
''', '''        self.activation, self.hold_ext = None, hold_ext   # hold_ext: candidate_hold_maintenance (official extension mode)
''')
r2('''        self.activation = a
        rt = self
''', '''        self.activation = a
        rt = self
        if self.hold_ext is not None:                     # extension mode: never rebind the HOLD instance methods
            p = self.hold_ext.register_phase(self.box, self)
            if p:
                self.activation = None
                return p
            self._watch.start()
            return []
''')
r2('''            self.closed = True
''', '''            self.closed = True
            if self.hold_ext is not None:
                self.hold_ext.unregister_phase(self.box)
''')
r2('''    def is_open(self):''', '''    def phase_handler(self, kind=None):
        return SERVICE_TOOL if kind == 'a2a' else None

    def phase_call(self, name, args):
        if name != SERVICE_TOOL:
            raise PermissionError('phase_tool_not_allowed')
        return {'ok': True, 'result': self.handle(args)}

    def is_open(self):''')
t = t.rstrip('\n') + '\n\n\nSaleRuntime.SERVICE_TOOL_NAME = SERVICE_TOOL\n' if '\nif __name__' not in t else \
    t.replace('\nif __name__', '\nSaleRuntime.SERVICE_TOOL_NAME = SERVICE_TOOL\n\n\nif __name__', 1)
p.write_text(t, encoding='utf-8')
print('ok')
