"""BOUNDARY_FIX_20261201 one-SKU parent service composition (STAGED SOURCE - NOT DEPLOYED, touches no pinned source).
Real hook order derived from decision_transport_launch.hold_maintenance() + hold_maintenance.install():
  1. hold_maintenance.install(kit, root, approval) patches kit.Toolbox.__init__ (instance run/call/forge denied),
     kit.Signer.do (sign/sign_jwt -> MaintenanceClosed), kit.agent_app (POST blocked), price_snapshot.
  2. decision_transport_launch requires verify_hold_install / install_ready before any quote.
  3. sell_phase.enable_sale_phase(kit, root, SaleGate) -> hm.enable_sale_phase(root, allows, card, tools, active).
  4. THIS module: sale_native.guarded_signer_class(kit.Signer) built OVER the HOLD-patched kit.Signer, so the HOLD
     sign_jwt refusal stays underneath the exact owner-bound permit; native_sale() is the only caller that opens a scope.
compose() never patches, unwraps or globally unlocks anything. It returns ready=False with explicit blockers unless
every hook exists; the parent supplies the HOLD install. CLI: `plan` is check-only (no keys, no network)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import sale_native as sn  # noqa: E402


def compose(kit, root, hm, sp=None):
    blockers = []
    rec = getattr(hm, '_INSTALL', None)
    if rec is None or rec.get('kit') is not kit:
        blockers.append('hold_maintenance_not_installed_for_this_kit')
    elif not hm.install_ready(Path(root)):
        blockers.append('hold_install_not_ready')
    if not callable(getattr(hm, 'enable_sale_phase', None)):
        blockers.append('hold_maintenance.enable_sale_phase_absent: sell_phase.enable_sale_phase calls a hook the HOLD '
                        'module does not define, so no released exact sale can pass HOLD Toolbox/Signer.do denial')
    if sp is not None and not callable(getattr(sp, 'enable_sale_phase', None)):
        blockers.append('sell_phase.enable_sale_phase_absent')
    blockers.append('no_fresh_official_price: proposal9692 TTL expired; pricing_patch_proposal not integrated')
    blockers.append('public_app_to_toolbox_to_sign_chain_not_exercised')
    guarded = sn.guarded_signer_class(kit.Signer)   # subclass of the (HOLD-patched) kit.Signer; nothing installed
    return {'ready': False, 'blockers': blockers, 'signer_class': guarded,
            'hook_order': ['hold_maintenance.install', 'verify_hold_install', 'sell_phase.enable_sale_phase',
                           'guarded_signer_class(kit.Signer)', 'native_sale(owned scope)']}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] != ['plan']:
        print('usage: sale_service_compose.py plan')
        return 2
    import agent_kit
    import hold_maintenance as hm
    import sell_phase as sp
    r = compose(agent_kit, sn.ROOT, hm, sp)
    print(json.dumps({'cmd': 'plan', 'check_only': True, 'ready': r['ready'], 'blockers': r['blockers'],
                      'hook_order': r['hook_order'], 'signatures': 0, 'installed': False}, ensure_ascii=False))
    return 0 if r['ready'] else 4


if __name__ == '__main__':
    sys.exit(main())
