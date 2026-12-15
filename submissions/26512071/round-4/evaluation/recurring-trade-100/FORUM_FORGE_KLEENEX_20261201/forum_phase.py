"""Forum phase object admitted by hold_maintenance.register_forum_phase (exact class from this exact file).
dispatch() is reached only from HOLD's denied run/call/forge for FORUM_TOOL. It never rebinds instance methods; it
calls the ORIGINAL SDK Toolbox functions (rec['refs']['__init__'][0]) through the one-forge gate.
- forge: Gate.admit_forge (single slot, exact permission) -> SDK forge (its sandbox test re-enters run('test')).
- run/call (non-test): Parent logic pin (gate) AND the verified sale phase must be open for this box."""
from pathlib import Path
import forum_forge_gate as gate_mod


class ForumPhase:
    def __init__(self, box, hold, gate, allow_call=False):
        rec = hold._INSTALL
        if rec is None:
            raise RuntimeError('hold_not_installed')
        self.box, self.hold, self.gate = box, hold, gate
        self.sdk_box = rec['refs']['__init__'][0]
        if self.sdk_box not in type(box).__mro__:
            raise RuntimeError('box_not_sdk_derived')
        if hold.FORUM_TOOL != gate_mod.ALLOWED:
            raise RuntimeError('tool_name_mismatch')
        self.allow_call = allow_call            # forge op registers with False: no posting during generation
        gate.guard_signer(box.ctx['signer'])

    def dispatch(self, name, box, a, kw):
        if box is not self.box:
            raise PermissionError('forum_phase_box_mismatch')
        if name == 'forge':
            if self.allow_call:
                return 'error: forum_phase: forge is not admitted in an announce registration'
            return self.gate.admit_forge(box, a[0], lambda args: self.sdk_box.forge(box, args))
        if name == 'run':
            tool, mode = a[0], (a[1] if len(a) > 1 else kw.get('mode'))
            args = a[2] if len(a) > 2 else kw.get('args')
            d = a[3] if len(a) > 3 else kw.get('d')
            refused = self.gate.run_refusal(box, tool, mode, d)
            if refused is not None:
                return refused
            if mode != 'test' and not (self.allow_call and self.hold.sale_phase_open(box)):
                return {'ok': False, 'error': 'forum_phase: posting only inside an open sale window'}
            self.gate._tls.run_admitted = mode != 'test'
            try:
                return self.sdk_box.run(box, tool, mode, args, d)
            finally:
                self.gate._tls.run_admitted = False
        if name == 'call':
            if not (self.allow_call and self.hold.sale_phase_open(box)):
                return {'ok': False, 'error': 'forum_phase: posting only inside an open sale window'}
            refused = self.gate.run_refusal(box, a[0], 'call', None)
            if refused is not None:
                return refused
            return self.sdk_box.call(box, a[0], a[1] if len(a) > 1 else kw.get('args'))
        raise PermissionError('forum_phase_method_not_allowed')
