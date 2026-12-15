"""BOOTSTRAP_SEAM_20261201_0318 - explicit opt-in parent bootstrap seam (SOURCE-ONLY, UNINSTALLED, never serves itself).

Closes sale_service `production_serve_requires_parent_hold_launch_composition` at the REAL parent seam
  PARENT_HOLD_LAUNCH -> bootstrap_hold -> transport.run -> main_launch -> scope install_hook(after=...) -> SDK cmd_run
without a CLI start and without a new service architecture:

  hold.install(kit, root, approval)                  # 1. parent: corrected candidate HMC (HOLD) installed first
  r = install(kit, hold, root, mode=..., state_dir=SD, authority_key=KEY, acceptance=ACC, shop_url=URL,
              signer_class=CLS, runtime_ref=REF)    # 2. this seam; validates EVERYTHING before any capability
  if r['installed']: after = r['cmd_run']            # 3. parent passes it as install_hook(after=...) or calls it
  else: keep HOLD (kit untouched)                    #    -> wraps the ORIGINAL cmd_run captured at step 2

Inside the wrapped cmd_run only two kit attributes that candidate HMC does NOT pin (kit.Mind, kit.serve) are wrapped for
the duration of the call and restored in `finally`. kit.Toolbox.__init__/Signer.do/agent_app (HMC refs) are never touched,
so install_ready() and the exact _BOX_GUARDS instance funcs stay identical. Binding happens when SDK cmd_run constructs
Mind(d, agent, model, toolbox, ctx, roles): the toolbox is the HOLD-guarded instance, then SaleRuntime(hold_ext=hold).load()
registers an extension phase (no rebinding). serve(app) gets ss.service_app over the SAME HOLD app only if composed.

The parent supplies activation (state_dir), key bytes, acceptance, shop_url and its own service signer class/runtime_ref
(sale_service.service_signer_class). This module never generates authority, never reads/copies key files, never writes
activation/acceptance, never unwraps Signer. Any problem => HOLD (unchanged HOLD app, default HOLD dispatch)."""
import hashlib
import hmac
import sys
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
SALE_DIR = HERE.parent / 'SALE_NATIVE_OPUS_20261201'
for _p in (str(HERE.parent), str(SALE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import sale_native as sn  # noqa: E402
import sale_service as ss  # noqa: E402

INJECTION = 'parent_cmd_run_bootstrap'
ACCEPT_SCHEMA = 'SALE_BOOTSTRAP_PARENT_ACCEPTANCE_V1'
CANDIDATE_HMC = (SALE_DIR / 'candidate_hold_maintenance.py').resolve()
MARK = 'sale_bootstrap_seam'


def bootstrap_sha():
    return sn.sha(Path(__file__))


def parent_acceptance(activation_id, mode, key):
    """Parent-only helper (fixture tests use an ephemeral key). The seam itself only verifies."""
    return ss.sign_authority({'schema': ACCEPT_SCHEMA, 'injection': INJECTION, 'accepted': True, 'mode': mode,
                              'activation_id': activation_id, 'source_closure_sha': ss.source_closure_sha(),
                              'bootstrap_sha256': bootstrap_sha()}, key)


def _acceptance_problems(acc, key, act_id, mode):
    if not isinstance(acc, dict) or acc.get('accepted') is not True or acc.get('injection') != INJECTION \
            or acc.get('schema') != ACCEPT_SCHEMA:
        return ['parent_bootstrap_not_accepted']
    au = acc.get('authority')
    if not (isinstance(key, bytes) and key) or not (isinstance(au, dict) and isinstance(au.get('mac'), str)) \
            or not hmac.compare_digest(au['mac'], hmac.new(key, ss._canon(acc), hashlib.sha256).hexdigest()):
        return ['parent_acceptance_mac']
    p = []
    if acc.get('mode') != mode:
        p.append('parent_acceptance_mode')
    if not act_id or acc.get('activation_id') != act_id:
        p.append('parent_acceptance_activation')
    if acc.get('source_closure_sha') != ss.source_closure_sha() or acc.get('bootstrap_sha256') != bootstrap_sha():
        p.append('parent_acceptance_source')
    return p


def _hold_problems(kit, hold, root):
    if not (isinstance(hold, types.ModuleType) and Path(getattr(hold, '__file__', '') or '').resolve() == CANDIDATE_HMC):
        return ['hold_module_not_candidate_hmc']
    rec = getattr(hold, '_INSTALL', None)
    if not isinstance(rec, dict) or rec.get('kit') is not kit:
        return ['hold_not_installed_for_this_kit']
    try:
        if str(Path(root).resolve()) != rec.get('root') or not hold.install_ready(Path(root)):
            return ['hold_install_not_ready']
    except Exception:
        return ['hold_install_not_ready']
    return []


def plan_problems(kit, hold, root, *, mode, state_dir, authority_key, acceptance, shop_url, signer_class, runtime_ref,
                  clock=time.time):
    """Pure pre-capability check (reads activation JSON + DB/approval readback via existing validators only)."""
    if mode not in ('production', 'fixture'):
        return ['mode']
    p = _hold_problems(kit, hold, root)
    if mode == 'production':
        if not (kit is sys.modules.get('agent_kit')
                and Path(getattr(kit, '__file__', '')).resolve() == (Path(sn.SDK) / 'agent_kit.py').resolve()):
            p.append('production_kit_not_sdk_module')
        if Path(root).resolve() != Path(sn.ROOT).resolve():
            p.append('production_root_mismatch')
    if not (isinstance(authority_key, bytes) and authority_key):
        p.append('authority_key_absent')
    try:
        act = ss._jl(Path(state_dir) / 'SALE_SERVICE_ACTIVATION.json')
    except (OSError, ValueError, TypeError):
        act = None
    if not isinstance(act, dict):
        return sorted(set(p + ['activation_absent']))
    p += ss.validate_activation(act, mode, clock())          # one unit/SKU/grade, price>0, TTL, price source, URL form
    p += _acceptance_problems(acceptance, authority_key, act.get('activation_id'), mode)
    if not (isinstance(shop_url, str) and shop_url.startswith(('https://', 'http://'))) or shop_url != act.get('shop_url'):
        p.append('shop_url_not_activation_url')
    if not (isinstance(signer_class, type) and isinstance(runtime_ref, dict)):
        p.append('service_signer_class_absent')
    if not callable(getattr(kit, 'cmd_run', None)) or not isinstance(getattr(kit, 'Mind', None), type) \
            or not callable(getattr(kit, 'serve', None)):
        p.append('kit_cmd_run_seam_absent')
    return sorted(set(p))


def install(kit, hold, root, *, mode, state_dir, authority_key, acceptance, shop_url, signer_class, runtime_ref,
            clock=time.time, next_cmd_run=None, trace=None):
    """Returns {'installed', 'state', 'problems', 'cmd_run', 'status'}. On ANY problem nothing is created or wrapped."""
    kw = dict(mode=mode, state_dir=state_dir, authority_key=authority_key, acceptance=acceptance, shop_url=shop_url,
              signer_class=signer_class, runtime_ref=runtime_ref, clock=clock)
    p = plan_problems(kit, hold, root, **kw)
    if p:
        return {'installed': False, 'state': 'HOLD', 'problems': p, 'cmd_run': None, 'status': None}
    original = next_cmd_run or kit.cmd_run
    if getattr(original, MARK, False):
        return {'installed': False, 'state': 'HOLD', 'problems': ['already_installed'], 'cmd_run': None, 'status': None}
    tr = trace if isinstance(trace, list) else []
    status = {'state': 'HOLD', 'problems': ['not_bound'], 'runtime': None, 'box': None}

    def bind(toolbox, ctx):
        """Called once, from the SDK-constructed Mind, with the HOLD-guarded toolbox. Re-validates (TOCTOU)."""
        tr.append('bind')
        q = plan_problems(kit, hold, root, **kw)
        if not q and not (hold._guarded(toolbox) and getattr(toolbox, 'ctx', None) is ctx):
            q = ['box_not_hold_guarded']
        if not q and not (isinstance(ctx, dict) and all(k in ctx for k in ('signer', 'market', 'tokens', 'addresses'))):
            q = ['authenticated_ctx_missing']
        if not q and type(ctx['signer']) is not signer_class:
            q = ['ctx_signer_not_parent_service_class']
        if not q and ctx.get('shop_url', shop_url) != shop_url:
            q = ['ctx_shop_url_mismatch']
        if q:
            status.update(state='HOLD', problems=q)
            return
        ctx.setdefault('shop_url', shop_url)             # parent-supplied, HMAC-bound by activation; drift closes later
        rt = ss.SaleRuntime(toolbox, _sdk_toolbox(kit), root, state_dir, mode, clock=clock,
                            shop=ctx.get('name') or sn.SHOP, authority_key=authority_key, hold_ext=hold)
        runtime_ref['rt'] = rt
        q = rt.load()                                     # authority binding/env/revocation + hold.register_phase
        if q:
            runtime_ref.pop('rt', None)
            status.update(state='HOLD', problems=q)
            return
        tr.append('runtime')
        status.update(state='COMPOSED', problems=[], runtime=rt, box=toolbox)

    def sale_cmd_run(a):
        mind_cls, serve = kit.Mind, kit.serve

        class BootstrapMind(mind_cls):
            def __init__(self, d, agent, model, toolbox, ctx, roles, *x, **k):
                bind(toolbox, ctx)
                super().__init__(d, agent, model, toolbox, ctx, roles, *x, **k)
        BootstrapMind.__qualname__ = mind_cls.__qualname__        # official Mind behaviour; name checks unchanged
        BootstrapMind.__name__ = mind_cls.__name__

        def bootstrap_serve(app, port, *x, **k):
            rt, box = status['runtime'], status['box']
            if status['state'] == 'COMPOSED' and getattr(app, 'original_app', None) is not None:
                tr.append('serve_composed')
                held = app
                app = ss.service_app(lambda *_: held, root, getattr(a, 'name', None), None, box, [shop_url], rt)
            else:
                tr.append('serve_hold')
            return serve(app, port, *x, **k)
        kit.Mind, kit.serve = BootstrapMind, bootstrap_serve
        tr.append('original_cmd_run')
        try:
            return original(a)
        finally:
            kit.Mind, kit.serve = mind_cls, serve
    setattr(sale_cmd_run, MARK, True)
    tr.append('installed')
    return {'installed': True, 'state': 'ARMED', 'problems': [], 'cmd_run': sale_cmd_run, 'status': status}


def _sdk_toolbox(kit):
    tb = kit.Toolbox
    if not any(isinstance(k, type) and k.__name__ == 'Toolbox' and k.__module__ == 'agent_kit' for k in tb.__mro__):
        raise sn.Refuse('toolbox_not_sdk')
    return tb
