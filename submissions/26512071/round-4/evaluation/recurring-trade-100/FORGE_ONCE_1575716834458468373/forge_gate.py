"""Hard one-shot admission gate for the official Toolbox.forge (task-local; stdlib only).

Scope: the whole generation that installs it (every forge in this actor process, any name).
- Only ALLOWED may reach the original kit.Toolbox.forge, at most ONCE across all OS processes:
  admission.json is created with O_CREAT|O_EXCL and fsynced BEFORE the original runs and is never
  removed (crash after admission = cap consumed; conservative). There is no reset API.
- Every refused attempt writes its own O_EXCL denied/<ns>-<pid>-<tid>-<rand>.json event first.
- The new tool's run is refused BEFORE signer.grant in any non-test mode unless the parent accepted
  the exact logic pin (PARENT_RUN_ACCEPTANCE.json in the fixed TASK directory). Its test mode is only
  allowed inside the admitted forge, under the existing SDK TestIsolatedToolbox test_capabilities scope.
- A second layer wraps the existing signer instance's grant for ALLOWED (cached/unbound run routes).
The config is fixed in this module; callers never choose counter, config or path.
"""
import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path

TASK = Path(__file__).resolve().parent
ALLOWED = 'demand_quote_guard_100'
MARKER = 'FORGE_ONCE_1575716834458468373/forge_gate/v1'
# Exact permission the one admitted forge must request (= safe_restock_100 v8); no new capability grants.
EXPECTED_PERMISSION = {'network': ['market.ourolabs.ai'], 'write': ['restock_records'], 'identity': ['shop'],
                       'wallet': ['pay'], 'pay_limit': 100000, 'timeout': 120}


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False, default=str).encode('utf-8')


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    try:
        return sha_bytes(Path(p).read_bytes())
    except OSError:
        return None


class GateConfig:
    """Immutable fixed configuration. LIVE is the only production instance."""
    __slots__ = ('state', 'run_acceptance', 'kind')

    def __init__(self, state, run_acceptance, kind):
        object.__setattr__(self, 'state', Path(state))
        object.__setattr__(self, 'run_acceptance', Path(run_acceptance))
        object.__setattr__(self, 'kind', kind)

    def __setattr__(self, k, v):
        raise AttributeError('GateConfig is immutable')


LIVE = GateConfig(TASK / 'gate_state' / 'live', TASK / 'PARENT_RUN_ACCEPTANCE.json', 'live')


def test_config(tmp):
    """Disposable TEST instance (tests only). Refuses to alias the live counter."""
    tmp = Path(tmp).resolve()
    if LIVE.state.resolve() == tmp or LIVE.state.resolve() in tmp.parents or tmp in LIVE.state.resolve().parents:
        raise ValueError('test config may not alias the live counter')
    return GateConfig(tmp / 'state', tmp / 'PARENT_RUN_ACCEPTANCE.json', 'test')


def _excl_write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o444)
    try:
        os.write(fd, canon(obj))
        os.fsync(fd)
    finally:
        os.close(fd)


class Gate:
    def __init__(self, config):
        if not isinstance(config, GateConfig):
            raise TypeError('GateConfig required')
        self.cfg = config
        self._lock = threading.Lock()
        self._tls = threading.local()

    # ---------------- durable evidence
    def deny(self, kind, name, reason, extra=None):
        ev = {'marker': MARKER, 'kind': kind, 'name': name, 'reason': reason, 'at': time.time(), 'pid': os.getpid(),
              'thread': threading.get_ident()}
        if extra:
            ev.update(extra)
        fn = '%d-%d-%d-%s.json' % (time.time_ns(), os.getpid(), threading.get_ident(), secrets.token_hex(4))
        try:
            _excl_write(self.cfg.state / 'denied' / fn, ev)
        except OSError:
            pass                                   # denial itself never depends on evidence I/O succeeding
        return ev

    def status(self):
        s = self.cfg.state
        adm, ent, done = s / 'admission.json', s / 'original_enter.json', s / 'completion.json'
        state = 'OPEN'
        if adm.exists():
            state = 'COMPLETED' if done.exists() else 'ADMITTED_UNRESOLVED'
        return {'marker': MARKER, 'kind': self.cfg.kind, 'state': state, 'admission_exists': adm.exists(),
                'original_enter_exists': ent.exists(), 'completion_exists': done.exists(),
                'denied_events': len(list((s / 'denied').glob('*.json'))) if (s / 'denied').is_dir() else 0,
                'run_accepted': self.run_pin() is not None}

    def run_pin(self):
        try:
            a = json.loads(self.cfg.run_acceptance.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        pin = a.get('logic_sha256') if isinstance(a, dict) else None
        ok = isinstance(a, dict) and a.get('accepted') is True and a.get('tool') == ALLOWED and a.get('marker') == MARKER \
            and isinstance(pin, str) and len(pin) == 64
        return pin if ok else None

    def forging(self):
        return getattr(self._tls, 'forging', False)

    # ---------------- forge admission
    def admit_forge(self, toolbox, args, original):
        """original(args) is the bound super().forge. Returns its result only if admitted."""
        name = str(args.get('name', '')).strip() if isinstance(args, dict) else ''
        meta = {}
        if isinstance(args, dict):
            meta = {'args_sha256': sha_bytes(canon(args)),
                    'logic_sha256': sha_bytes(args['logic'].encode('utf-8')) if isinstance(args.get('logic'), str) else None,
                    'test_sha256': sha_bytes(args['test'].encode('utf-8')) if isinstance(args.get('test'), str) else None,
                    'permission': args.get('permission')}
        if name != ALLOWED:
            self.deny('forge', name, 'name_not_allowed_in_gated_generation', meta)
            return 'error: forge_gate: only %s may be forged in this generation (one admitted forge total)' % ALLOWED
        if args.get('permission') != EXPECTED_PERMISSION:
            self.deny('forge', name, 'permission_not_exact', meta)
            return 'error: forge_gate: permission must equal exactly %s' % json.dumps(EXPECTED_PERMISSION)
        if not self._lock.acquire(blocking=False):
            self.deny('forge', name, 'concurrent_forge_in_process', meta)
            return 'error: forge_gate: another forge is in progress; refused'
        try:
            try:
                _excl_write(self.cfg.state / 'admission.json', dict(meta, marker=MARKER, name=name, at=time.time(),
                                                                    pid=os.getpid()))
            except FileExistsError:
                self.deny('forge', name, 'cap_exhausted_one_forge_total', meta)
                return 'error: forge_gate: the single allowed forge was already admitted; no retry or reforge'
            except OSError as e:
                self.deny('forge', name, 'admission_state_unavailable:' + type(e).__name__, meta)
                return 'error: forge_gate: admission state unavailable; refused'
            try:
                _excl_write(self.cfg.state / 'original_enter.json', {'at': time.time(), 'pid': os.getpid()})
            except OSError:
                pass
            self._tls.forging = True
            out, err = None, None
            try:
                out = original(args)
            except BaseException as e:            # recorded; admission stays consumed
                err = type(e).__name__
                raise
            finally:
                self._tls.forging = False
                rec = {'at': time.time(), 'pid': os.getpid(), 'exception': err,
                       'result': out if isinstance(out, (str, dict)) else repr(out)[:500]}
                d = Path(toolbox.dir) / name
                rec['installed_sha256'] = {f: sha_file(d / f) for f in ('permission.yml', 'logic.py', 'test.py', 'forge.json')}
                try:
                    _excl_write(self.cfg.state / 'completion.json', rec)
                except OSError:
                    pass
            return out
        finally:
            self._lock.release()

    # ---------------- run admission (before signer.grant)
    def run_refusal(self, toolbox, name, mode, d):
        target = {str(name)}
        if d is not None:
            target.add(Path(d).name)
        if not (target & {ALLOWED, '.new-' + ALLOWED}):
            return None
        if mode == 'test':
            if self.forging():
                return None                        # base forge's own test run; TestIsolatedToolbox scopes the signer
            self.deny('run', name, 'test_mode_outside_admitted_forge', {'mode': mode})
            return {'ok': False, 'error': 'forge_gate: %s test mode only inside the admitted forge' % ALLOWED}
        pin = self.run_pin()
        logic = sha_file(Path(d or (Path(toolbox.dir) / ALLOWED)) / 'logic.py')
        if pin is None or logic != pin:
            self.deny('run', name, 'run_blocked_parent_pin_required', {'mode': mode, 'logic_sha256': logic})
            return {'ok': False, 'error': 'forge_gate: %s is generation-only; run blocked until the parent accepts its exact pin' % ALLOWED}
        return None

    def guard_signer(self, signer):
        """Second layer on the existing signer instance: no wallet cap for ALLOWED outside the gated paths."""
        if getattr(signer, '_forge_gate', None) is self:
            return
        original = signer.grant
        gate = self

        def grant(tool, perm, seconds):
            if tool == ALLOWED:
                scoped = getattr(getattr(signer, '_test_scope', None), 'enabled', False)
                if not ((gate.forging() and scoped) or getattr(gate._tls, 'run_admitted', False)):
                    gate.deny('grant', tool, 'grant_outside_gated_path')
                    raise PermissionError('forge_gate: no capability for %s outside the gated path' % ALLOWED)
            return original(tool, perm, seconds)
        signer.grant = grant
        signer._forge_gate = self


def gated_toolbox(installed, gate):
    """Subclass of the ACTUALLY installed kit.Toolbox (DeskToolbox); every other method delegates unchanged."""
    class GatedToolbox(installed):
        forge_gate_marker = MARKER

        def __init__(self, root, ctx):
            super().__init__(root, ctx)
            gate.guard_signer(ctx['signer'])

        def forge(self, args):
            return gate.admit_forge(self, args, super().forge)

        def run(self, name, mode, args=None, d=None):
            refused = gate.run_refusal(self, name, mode, d)
            if refused is not None:
                return refused
            admitted = mode != 'test' and (name == ALLOWED or (d is not None and Path(d).name == ALLOWED))
            gate._tls.run_admitted = admitted
            try:
                return super().run(name, mode, args, d)
            finally:
                gate._tls.run_admitted = False
    GatedToolbox.__qualname__ = 'forge_gate.GatedToolbox(' + installed.__qualname__ + ')'
    return GatedToolbox
