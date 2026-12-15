"""Task-local admission gate for the scope-amendment generation (stdlib only). SOURCE ONLY: not installed live.

Adapted from FORGE_ONCE_1575716834458468373/forge_gate.py (sha d7c4958e...5438), which stays untouched and exhausted
forever; this gate has its own marker and state directory and never reads or writes the old one.
- Only ALLOWED (scope_restock_100a) with EXACTLY EXPECTED_PERMISSION may reach the original kit.Toolbox.forge.
- Slot 'original': at most once across all OS processes (O_EXCL admission.json fsynced BEFORE the original runs,
  never removed; a crash after admission consumes the slot).
- Slot 'correction': at most once, and only when the original slot COMPLETED and the parent wrote
  PARENT_CORRECTION_ADMISSION.json {accepted: true, marker, original_completion_sha256 == sha of that completion}.
- No reset API. Every refusal writes its own O_EXCL denied/ event.
- The tool's run is refused before signer.grant in any non-test mode unless PARENT_RUN_ACCEPTANCE.json pins the exact
  logic.py sha; its test mode only inside an admitted forge. Generation itself has zero monetary authority.
"""
import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path

TASK = Path(__file__).resolve().parent
ALLOWED = 'scope_restock_100a'
MARKER = 'SCOPE_EXPANSION_1575830041672032368/scope_forge_gate/v1'
OLD_GATE_STATE = TASK.parent / 'FORGE_ONCE_1575716834458468373' / 'gate_state'
EXPECTED_PERMISSION = {'network': ['market.ourolabs.ai'], 'write': ['scope_amendment_records'], 'identity': ['shop'],
                       'wallet': ['pay'], 'pay_limit': 100000, 'timeout': 120}
SLOTS = ('original', 'correction')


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
    __slots__ = ('state', 'run_acceptance', 'correction_admission', 'kind')

    def __init__(self, state, run_acceptance, correction_admission, kind):
        for k, v in (('state', Path(state)), ('run_acceptance', Path(run_acceptance)),
                     ('correction_admission', Path(correction_admission)), ('kind', kind)):
            object.__setattr__(self, k, v)
        old = OLD_GATE_STATE.resolve()
        st = self.state.resolve()
        if st == old or old in st.parents or st in old.parents:
            raise ValueError('scope gate may never alias the old exhausted gate state')

    def __setattr__(self, k, v):
        raise AttributeError('GateConfig is immutable')


LIVE = GateConfig(TASK / 'gate_state' / 'live', TASK / 'PARENT_RUN_ACCEPTANCE.json',
                  TASK / 'PARENT_CORRECTION_ADMISSION.json', 'live')


def test_config(tmp):
    tmp = Path(tmp).resolve()
    live = LIVE.state.resolve()
    if live == tmp or live in tmp.parents or tmp in live.parents:
        raise ValueError('test config may not alias the live counter')
    return GateConfig(tmp / 'state', tmp / 'PARENT_RUN_ACCEPTANCE.json', tmp / 'PARENT_CORRECTION_ADMISSION.json',
                      'test')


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

    def deny(self, kind, name, reason, extra=None):
        ev = dict(extra or {}, marker=MARKER, kind=kind, name=name, reason=reason, at=time.time(), pid=os.getpid())
        fn = '%d-%d-%d-%s.json' % (time.time_ns(), os.getpid(), threading.get_ident(), secrets.token_hex(4))
        try:
            _excl_write(self.cfg.state / 'denied' / fn, ev)
        except OSError:
            pass
        return ev

    def slot_state(self, slot):
        d = self.cfg.state / slot
        if not (d / 'admission.json').exists():
            return 'OPEN'
        return 'COMPLETED' if (d / 'completion.json').exists() else 'ADMITTED_UNRESOLVED'

    def status(self):
        s = self.cfg.state
        return {'marker': MARKER, 'kind': self.cfg.kind, 'slots': {k: self.slot_state(k) for k in SLOTS},
                'correction_admitted': self.correction_admitted(), 'run_accepted': self.run_pin() is not None,
                'denied_events': len(list((s / 'denied').glob('*.json'))) if (s / 'denied').is_dir() else 0}

    def _parent(self, path):
        try:
            a = json.loads(Path(path).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        return a if isinstance(a, dict) and a.get('accepted') is True and a.get('marker') == MARKER \
            and a.get('tool') == ALLOWED else None

    def correction_admitted(self):
        a = self._parent(self.cfg.correction_admission)
        done = sha_file(self.cfg.state / 'original' / 'completion.json')
        return bool(a and done and a.get('original_completion_sha256') == done
                    and isinstance(a.get('reason'), str) and a['reason'].strip())

    def run_pin(self):
        a = self._parent(self.cfg.run_acceptance)
        pin = a.get('logic_sha256') if a else None
        return pin if isinstance(pin, str) and len(pin) == 64 else None

    def forging(self):
        return getattr(self._tls, 'forging', False)

    def _next_slot(self):
        if self.slot_state('original') == 'OPEN':
            return 'original', None
        if self.slot_state('original') != 'COMPLETED':
            return None, 'original_admitted_unresolved'
        if self.slot_state('correction') != 'OPEN':
            return None, 'cap_exhausted_original_and_correction'
        if not self.correction_admitted():
            return None, 'correction_requires_parent_admission'
        return 'correction', None

    def admit_forge(self, toolbox, args, original):
        name = str(args.get('name', '')).strip() if isinstance(args, dict) else ''
        meta = {}
        if isinstance(args, dict):
            meta = {'args_sha256': sha_bytes(canon(args)),
                    'logic_sha256': sha_bytes(args['logic'].encode('utf-8')) if isinstance(args.get('logic'), str)
                    else None, 'permission': args.get('permission')}
        if name != ALLOWED:
            self.deny('forge', name, 'name_not_allowed', meta)
            return 'error: scope_forge_gate: only %s may be forged in this generation' % ALLOWED
        if args.get('permission') != EXPECTED_PERMISSION:
            self.deny('forge', name, 'permission_not_exact', meta)
            return 'error: scope_forge_gate: permission must equal exactly %s' % json.dumps(EXPECTED_PERMISSION)
        if not self._lock.acquire(blocking=False):
            self.deny('forge', name, 'concurrent_forge_in_process', meta)
            return 'error: scope_forge_gate: another forge is in progress; refused'
        try:
            slot, why = self._next_slot()
            if slot is None:
                self.deny('forge', name, why, meta)
                return 'error: scope_forge_gate: ' + why
            try:
                _excl_write(self.cfg.state / slot / 'admission.json',
                            dict(meta, marker=MARKER, slot=slot, name=name, at=time.time(), pid=os.getpid()))
            except FileExistsError:
                self.deny('forge', name, 'slot_race_lost:' + slot, meta)
                return 'error: scope_forge_gate: slot already admitted; no retry'
            except OSError as e:
                self.deny('forge', name, 'admission_state_unavailable:' + type(e).__name__, meta)
                return 'error: scope_forge_gate: admission state unavailable; refused'
            self._tls.forging = True
            out, err = None, None
            try:
                out = original(args)
            except BaseException as e:
                err = type(e).__name__
                raise
            finally:
                self._tls.forging = False
                rec = {'at': time.time(), 'pid': os.getpid(), 'slot': slot, 'exception': err,
                       'result': out if isinstance(out, (str, dict)) else repr(out)[:500]}
                d = Path(getattr(toolbox, 'dir', '.')) / name
                rec['installed_sha256'] = {f: sha_file(d / f) for f in ('permission.yml', 'logic.py', 'test.py')}
                try:
                    _excl_write(self.cfg.state / slot / 'completion.json', rec)
                except OSError:
                    pass
            return out
        finally:
            self._lock.release()

    def run_refusal(self, toolbox, name, mode, d):
        target = {str(name)} | ({Path(d).name} if d is not None else set())
        if not (target & {ALLOWED, '.new-' + ALLOWED}):
            return None
        if mode == 'test':
            if self.forging():
                return None
            self.deny('run', name, 'test_mode_outside_admitted_forge', {'mode': mode})
            return {'ok': False, 'error': 'scope_forge_gate: test mode only inside the admitted forge'}
        pin = self.run_pin()
        logic = sha_file(Path(d or (Path(toolbox.dir) / ALLOWED)) / 'logic.py')
        if pin is None or logic != pin:
            self.deny('run', name, 'run_blocked_parent_pin_required', {'mode': mode, 'logic_sha256': logic})
            return {'ok': False, 'error': 'scope_forge_gate: generation-only; run blocked until parent pin'}
        return None

    def guard_signer(self, signer):
        if getattr(signer, '_scope_forge_gate', None) is self:
            return
        original, gate = signer.grant, self

        def grant(tool, perm, seconds):
            if tool == ALLOWED:
                scoped = getattr(getattr(signer, '_test_scope', None), 'enabled', False)
                if not ((gate.forging() and scoped) or getattr(gate._tls, 'run_admitted', False)):
                    gate.deny('grant', tool, 'grant_outside_gated_path')
                    raise PermissionError('scope_forge_gate: no capability for %s outside the gated path' % ALLOWED)
            return original(tool, perm, seconds)
        signer.grant = grant
        signer._scope_forge_gate = self


def gated_toolbox(installed, gate):
    class GatedToolbox(installed):
        scope_forge_gate_marker = MARKER

        def __init__(self, root, ctx):
            super().__init__(root, ctx)
            gate.guard_signer(ctx['signer'])

        def forge(self, args):
            return gate.admit_forge(self, args, super().forge)

        def run(self, name, mode, args=None, d=None):
            refused = gate.run_refusal(self, name, mode, d)
            if refused is not None:
                return refused
            gate._tls.run_admitted = mode != 'test' and (name == ALLOWED or (d is not None and Path(d).name == ALLOWED))
            try:
                return super().run(name, mode, args, d)
            finally:
                gate._tls.run_admitted = False
    GatedToolbox.__qualname__ = 'scope_forge_gate.GatedToolbox(' + installed.__qualname__ + ')'
    return GatedToolbox
