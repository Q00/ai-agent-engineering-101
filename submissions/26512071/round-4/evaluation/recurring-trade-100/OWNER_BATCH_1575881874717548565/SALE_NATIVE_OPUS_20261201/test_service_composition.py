"""HOLD composition: real hold_maintenance wrappers applied to THROWAWAY subclasses of the SDK classes (global SDK
untouched). Guarded signer over HOLD-patched Signer must refuse even an exact in-deadline permit; Toolbox call denied."""
import json, sys, types, unittest, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import test_boundary_ownership as tbo  # noqa: E402  (sets SDK path)
import sale_native as sn, agent_kit, maroo, hold_maintenance as hm, sell_phase as sp  # noqa: E402
import sale_service_compose as sc  # noqa: E402


class HoldComposition(unittest.TestCase):
    def test_hold_blocks_exact_permit_and_toolbox_compose_not_ready(self):
        sdk_do, sdk_init = agent_kit.Signer.__dict__['do'], agent_kit.Toolbox.__dict__['__init__']
        S = type('HoldSigner', (agent_kit.Signer,), {}); S.do = hm._patch_signer_do(S)
        T = type('HoldToolbox', (agent_kit.Toolbox,), {}); T.__init__ = hm._patch_toolbox_init(T)
        kit = types.SimpleNamespace(Signer=S, Toolbox=T)
        r = sc.compose(kit, tbo.ROOT, hm, sp)
        print('COMPOSE', json.dumps({k: r[k] for k in ('ready', 'blockers')}), file=sys.stderr)
        self.assertFalse(r['ready'])
        self.assertTrue(any(b.startswith('hold_maintenance.enable_sale_phase_absent') for b in r['blockers']))
        self.assertTrue(issubclass(r['signer_class'], S))
        G = sn.guarded_signer_class(S, clock=lambda: tbo.FIXTURE_CLOCK)   # in-deadline fixture clock
        signer = G({'shop': maroo.Wallet.generate()}, HERE)
        try:
            g = tbo.g_for('hold-task-0001')
            signer.open_scope(sn.Permit(g, tbo.SHOP, tbo.URL))
            cap = signer.grant(sn.TOOL, {'wallet': ['sign_jwt'], 'identity': ['shop']}, 10)
            signer.close_scope()
            body = json.dumps({'cap': cap, 'op': 'sign_jwt', 'role': 'shop', 'payload': tbo.payload(g)}).encode()
            with urllib.request.urlopen(urllib.request.Request(signer.url, data=body), timeout=20) as f:
                out = json.loads(f.read())
            print('HOLD_EXACT_PERMIT', out, file=sys.stderr)
            self.assertIn('MaintenanceClosed', out.get('error', ''))
            self.assertEqual(signer.obligations, [])
            box = T(HERE, {'signer': signer, 'tokens': {}, 'market': 'http://127.0.0.1:9', 'name': 'x', 'addresses': {}})
            with self.assertRaises(hm.MaintenanceClosed):
                box.call(sn.TOOL, {})
        finally:
            signer.http.shutdown(); signer.http.server_close()
        self.assertIs(agent_kit.Signer.__dict__['do'], sdk_do)
        self.assertIs(agent_kit.Toolbox.__dict__['__init__'], sdk_init)


if __name__ == '__main__':
    unittest.main(verbosity=2)
