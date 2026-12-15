"""PRODUCTION_COMPOSITION_20261201T0240 parent-injection adapter (STAGED SOURCE - NOT DEPLOYED, never serves).
Closes the sale_service `production_serve_requires_parent_hold_launch_composition` seam WITHOUT a CLI start: the
parent calls it from inside its existing HOLD bootstrap (after bootstrap_hold/hold_maintenance.install), passing the
HOLD-installed kit, the hm module, its own initialised HOLD Toolbox and an explicit HMAC-signed acceptance.

  prep = prepare(kit, hm, root)                                   # before the parent builds ctx['signer']
  signer = prep['signer_class'](wallets, root)                   # PARENT instantiates (adapter never sees keys)
  box = kit.Toolbox(root, ctx)                                    # parent's initialised HOLD Toolbox, ctx unchanged
  r = compose(kit, hm, root, box, prep, mode='production', state_dir=SD, authority_key=KEY, acceptance=ACC,
              name=NAME, mind=MIND, public=[SHOP_URL])
  if r['state'] == 'COMPOSED': kit.serve(r['app'], port)         # PARENT serves; otherwise keep its HOLD app

The adapter never patches/unwraps globals, never writes activation/authority/acceptance, never reads keys or wallets and
never serves. Anything not exactly accepted => state HOLD, app None, box keeps its HOLD instance denials.
The signed-sale path is the unchanged SaleRuntime (claim journal, unit/TTL/price reader, authority, fresh cost checks)."""
import hashlib
import hmac
import inspect
import sys
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import sale_native as sn  # noqa: E402
import sale_service as ss  # noqa: E402

INJECTION = 'parent_hold_bootstrap'
ACCEPT_SCHEMA = 'SALE_SERVICE_PARENT_ACCEPTANCE_V1'


def parent_acceptance(activation_id, mode, key):
    """Parent-only helper (key = parent private HMAC key bytes). The adapter itself only verifies."""
    return ss.sign_authority({'schema': ACCEPT_SCHEMA, 'injection': INJECTION, 'accepted': True, 'mode': mode,
                              'activation_id': activation_id, 'source_closure_sha': ss.source_closure_sha(),
                              'adapter_sha256': sn.sha(Path(__file__))}, key)


def _acceptance_problems(acc, key, act_id, mode):
    if not isinstance(acc, dict) or acc.get('accepted') is not True or acc.get('injection') != INJECTION \
            or acc.get('schema') != ACCEPT_SCHEMA:
        return ['parent_injection_not_accepted']
    au = acc.get('authority')
    if not key or not (isinstance(au, dict) and isinstance(au.get('mac'), str)) or not hmac.compare_digest(
            au['mac'], hmac.new(key, ss._canon(acc), hashlib.sha256).hexdigest()):
        return ['parent_acceptance_mac']
    p = []
    if acc.get('mode') != mode:
        p.append('parent_acceptance_mode')
    if not act_id or acc.get('activation_id') != act_id:
        p.append('parent_acceptance_activation')
    if acc.get('source_closure_sha') != ss.source_closure_sha() or acc.get('adapter_sha256') != sn.sha(Path(__file__)):
        p.append('parent_acceptance_source')
    return p


def _install_problems(kit, hm, root):
    rec = getattr(hm, '_INSTALL', None)
    if not isinstance(rec, dict) or rec.get('kit') is not kit:
        return ['hold_maintenance_not_installed_for_this_kit'], None
    try:
        ready = hm.install_ready(Path(root))
    except Exception:
        ready = False
    if not ready:
        return ['hold_install_not_ready'], None
    orig = [f for o, a, f in rec.get('originals') or [] if o is kit.Signer and a == 'do']
    if len(orig) != 1 or not callable(orig[0]):
        return ['hold_original_signer_do_absent'], None
    return [], orig[0]


def _production_problems(kit, hm):
    p = []
    sdk = sys.modules.get('agent_kit')
    if not (isinstance(kit, types.ModuleType) and kit is sdk
            and Path(kit.__file__).resolve() == (Path(sn.SDK) / 'agent_kit.py').resolve()):
        p.append('production_kit_not_sdk_module')
    hmf = getattr(hm, '__file__', '') or ''
    if not (isinstance(hm, types.ModuleType) and Path(hmf).name == 'hold_maintenance.py'
            and Path(hmf).resolve().parent == HERE.parent):
        p.append('production_hold_module_not_hold_maintenance')
    return p


def prepare(kit, hm, root):
    """Signer class for the PARENT to instantiate with its own wallets: SaleGuardedSigner over a bridge whose base is
    the HOLD kit.Signer (sign/sign_jwt refused) and which reaches the ORIGINAL SDK Signer.do (recorded by the HOLD
    install) only for an exact sale permit of the open runtime."""
    p, orig_do = _install_problems(kit, hm, root)
    if p:
        return {'ok': False, 'problems': p, 'signer_class': None, 'runtime_ref': {}}
    ref = {}
    cls = ss.service_signer_class(kit.Signer, types.SimpleNamespace(do=orig_do), ref)
    return {'ok': True, 'problems': [], 'signer_class': cls, 'runtime_ref': ref, 'kit': kit}


def compose(kit, hm, root, box, prep, *, mode, state_dir, authority_key, acceptance, name, mind, public,
            clock=time.time):
    """Returns {'state': 'COMPOSED'|'HOLD', 'problems', 'app', 'runtime'}. Never serves, never writes outside state_dir
    (only SaleRuntime journals there once open)."""
    hold = lambda p: {'state': 'HOLD', 'problems': p, 'app': None, 'runtime': None}  # noqa: E731
    p = []
    if mode not in ('production', 'fixture'):
        return hold(['mode'])
    if mode == 'production':
        p += _production_problems(kit, hm)
    p += _install_problems(kit, hm, root)[0]
    if not (isinstance(prep, dict) and prep.get('ok') and prep.get('kit') is kit):
        p.append('adapter_not_prepared_for_this_kit')
    sd = Path(state_dir)
    try:
        act = ss._jl(sd / 'SALE_SERVICE_ACTIVATION.json')
    except (OSError, ValueError):
        act = None
    if not isinstance(act, dict):
        p.append('activation_absent')
        act = {}
    p += _acceptance_problems(acceptance, authority_key, act.get('activation_id'), mode)
    if act:
        p += ss.validate_activation(act, mode, clock())               # exact one unit/SKU/grade, TTL, price source
    if not isinstance(box, kit.Toolbox) or not all(k in box.__dict__ for k in ('run', 'call', 'forge', 'handler')):
        p.append('box_not_hold_guarded_toolbox')
    ctx = getattr(box, 'ctx', None)
    if not (isinstance(ctx, dict) and all(k in ctx for k in ('signer', 'market', 'tokens', 'addresses'))):
        p.append('authenticated_ctx_missing')
    elif not (prep.get('signer_class') and type(ctx['signer']) is prep['signer_class']):
        p.append('signer_not_prepared_service_class')
    if p:
        return hold(sorted(set(p)))
    rt = ss.SaleRuntime(box, kit_sdk_toolbox(kit), root, sd, mode, clock=clock, shop=name, authority_key=authority_key)
    prep['runtime_ref']['rt'] = rt
    p = rt.load()                                                     # authority bind, env, revocation (unchanged)
    if p:
        prep['runtime_ref'].pop('rt', None)
        return hold(p)
    hold_factory = kit.agent_app
    if getattr(hold_factory(root, name, mind, box, public), 'original_app', None) is None:
        rt.close('agent_app_not_hold_wrapped')
        prep['runtime_ref'].pop('rt', None)
        return hold(['agent_app_not_hold_wrapped'])
    return {'state': 'COMPOSED', 'problems': [], 'runtime': rt,
            'app': ss.service_app(hold_factory, root, name, mind, box, public, rt)}


def kit_sdk_toolbox(kit):
    """Class whose run() is the SDK Toolbox.run (HOLD denies only per instance). Must derive from the genuine SDK."""
    tb = kit.Toolbox
    if not any(inspect.isclass(k) and k.__name__ == 'Toolbox' and k.__module__ == 'agent_kit' for k in tb.__mro__):
        raise sn.Refuse('toolbox_not_sdk')
    return tb
