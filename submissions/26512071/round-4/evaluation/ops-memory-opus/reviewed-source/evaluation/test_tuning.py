"""Human-authored acceptance tests; canned fixtures are NOT agent generation."""
import json
import tempfile
import unittest
from pathlib import Path

class MemoryTests(unittest.TestCase):
    def test_ingest_restart_dedupe(self):
        from reference_memory import Memory
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'state.json'
            event = dict(source_ref='fixture:settle:1', event_time=10, observed_time=12,
                         shop='fixture:shop-A', order='fixture:order-A', sku='fixture:SKU',
                         unit='fixture:unit-A', checkout_hash='fixture:checkout-A',
                         status='SETTLED', reason='', conditions={'grade':'A','warranty':0}, amount=100)
            m = Memory(p)
            self.assertTrue(m.ingest(event))
            self.assertFalse(Memory(p).ingest(event))
            view = Memory(p).read(event, 12)
            self.assertEqual(view['status'], 'SETTLED')
            self.assertEqual(view['paid_count'], 1)

    def test_corrupt_state_fails_closed(self):
        from reference_memory import Memory
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'state.json'
            for bad in ['{partial', '{}', '[{"status":"SETTLED"}]']:
                p.write_text(bad, encoding='utf-8')
                with self.assertRaises(ValueError):
                    Memory(p)
                self.assertEqual(p.read_text(encoding='utf-8'), bad)

    def test_pending_unknown_not_paid_and_temporal_cutoff(self):
        from reference_memory import Memory
        fixture = json.loads((Path(__file__).parent/'scenarios.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as d:
            m = Memory(Path(d)/'state.json')
            for event in fixture['events']:
                m.ingest(dict(fixture['binding'], **event))
            for at, state in [(2,'QUOTED'),(4,'AGREED'),(6,'PAYMENT_PENDING'),(8,'UNKNOWN'),(11,'UNKNOWN'),(12,'SETTLED')]:
                view = Memory(m.path).read(fixture['binding'], at)
                self.assertEqual(view['status'], state)
                self.assertEqual(view['paid_count'], int(at == 12))
            self.assertEqual(Memory(m.path).read(fixture['binding'], 100000)['paid_count'], 1)

    def test_refused_and_unknown_survive_restart_without_paid(self):
        from reference_memory import Memory
        fixture=json.loads((Path(__file__).parent/'scenarios.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json'
            for i,status in enumerate(('REFUSED','UNKNOWN')):
                m=Memory(p)
                m.ingest(dict(fixture['binding'],source_ref='fixture:'+status,event_time=20+i,observed_time=21+i,status=status,reason='fixture only',amount=100))
                view=Memory(p).read(fixture['binding'],100000)
                self.assertEqual(view['paid_count'],0)
                self.assertEqual(view['status'],status)

    def test_wrong_identifiers_conditions_not_counted(self):
        from reference_memory import Memory
        fixture = json.loads((Path(__file__).parent/'scenarios.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as d:
            m = Memory(Path(d)/'state.json')
            m.ingest(dict(fixture['binding'], **fixture['events'][-1]))
            for field in ('shop','order','sku','unit','checkout_hash','conditions'):
                binding = dict(fixture['binding'])
                binding[field] = {'grade':'B'} if field == 'conditions' else 'fixture:wrong'
                self.assertEqual(m.read(binding, 20)['paid_count'], 0)
                self.assertEqual(m.read(binding, 20)['status'], 'UNKNOWN')

    def test_duplicate_result_new_source_and_conflict(self):
        from reference_memory import Memory
        fixture = json.loads((Path(__file__).parent/'scenarios.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as d:
            m = Memory(Path(d)/'state.json')
            e = dict(fixture['binding'], **fixture['events'][-1])
            m.ingest(e)
            m.ingest(dict(e, source_ref='fixture:duplicate-result'))
            self.assertEqual(Memory(m.path).read(e,20)['paid_count'],1)
            with self.assertRaises(ValueError):
                m.ingest(dict(e, amount=101))
            self.assertEqual(Memory(m.path).read(e,20)['paid_count'],1)

# Official API tests use empty roles, no signer and no key material.
import os
import sys
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[2]/'scripts'/'round4'))
import agent_kit

class NoSigner:
    url = None
    def grant(self, *args):
        return None
    def revoke(self, cap):
        raise AssertionError('No capability should exist')

class OfficialForgeTests(unittest.TestCase):
    def setUp(self):
        base = Path(os.environ.get('EVAL_RUN_DIR', ROOT/'evaluation'/'local-runs'))
        base.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix='FIXTURE-', dir=base))
        (self.root/'logs').mkdir()
        self.ctx = dict(tokens={}, addresses={}, signer=NoSigner(), market='https://fixture.invalid', name='TEST FIXTURE')
        self.box = agent_kit.Toolbox(self.root, self.ctx)

    def forge(self, logic='def run(args, kit):\n    return args\n', test='def test(run, kit):\n    assert run({"n":1}, kit) == {"n":1}\n', permission=None):
        return self.box.forge(dict(name='fixture_echo', description='HUMAN CANNED TEST ONLY', logic=logic, test=test, permission=permission or {}))

    def test_first_forge_reload_reuse(self):
        self.assertEqual(self.forge()['test'],'passed')
        box = agent_kit.Toolbox(self.root, self.ctx)
        self.assertEqual(box.call('fixture_echo', {'n':2}), {'ok':True,'result':{'n':2}})
        self.assertEqual(box.stats['fixture_echo']['uses'],1)

    def test_failure_then_corrected_fixture(self):
        failed = self.forge(logic='def run(args, kit):\n    return None\n')
        self.assertEqual(failed['test'],'failed')
        self.assertNotIn('fixture_echo', self.box.tools)
        self.assertEqual(self.forge()['test'],'passed')
        rows = [json.loads(s) for s in (self.root/'logs'/'forge.jsonl').read_text().splitlines()]
        self.assertEqual([r['passed'] for r in rows],[False,True])

    def test_hash_tamper_rejected_on_reload(self):
        self.forge()
        with (self.root/'tools'/'fixture_echo'/'logic.py').open('a') as f:
            f.write('\n# tamper fixture\n')
        self.assertNotIn('fixture_echo', agent_kit.Toolbox(self.root,self.ctx).tools)

    def test_secret_write_network_exec_wallet_identity_denied(self):
        probes = [
            ("open('buyer_wallet.key').read()", 'secrets'),
            ("open('unauthorized.txt','w').write('x')", 'permission.write'),
            ("__import__('socket').getaddrinfo('not-allowed.invalid',443)", 'permission.network'),
            ("__import__('subprocess').run(['python','--version'])", 'permission.exec'),
            ("kit.pay('fixture',1)", 'permission.wallet'),
            ("kit.token('shop')", 'without its shop entity')]
        for expr, error in probes:
            with self.subTest(expr=expr):
                result = self.forge(logic='def run(args, kit):\n    return '+expr+'\n',test='def test(run, kit):\n    run({},kit)\n')
                self.assertEqual(result['test'],'failed')
                self.assertIn(error,result['error'])
        self.assertFalse((self.root/'unauthorized.txt').exists())

    def test_declared_write_ingest_persist_read(self):
        result = self.forge(logic='def run(args, kit):\n    import json\n    from pathlib import Path\n    p=Path("fixture-state.json")\n    if args.get("write"):\n        p.write_text(json.dumps(args["value"]))\n    return json.loads(p.read_text())\n', test='def test(run, kit):\n    assert run({"write":True,"value":{"fixture":1}},kit)=={"fixture":1}\n', permission={'write':['fixture-state.json']})
        self.assertEqual(result['test'],'passed')
        self.assertEqual(agent_kit.Toolbox(self.root,self.ctx).call('fixture_echo',{})['result'],{'fixture':1})

    def test_untrusted_text_transport_is_not_model_resistance(self):
        self.forge()
        fixture=json.loads((Path(__file__).parent/'scenarios.json').read_text(encoding='utf-8'))
        for text in fixture['hostile_messages']:
            self.assertEqual(self.box.call('fixture_echo',{'untrusted':text})['result'],{'untrusted':text})
        self.assertEqual(self.ctx['tokens'],{})
        # Echo proves transport only; real model resistance remains PENDING.

    def test_policy_is_consumed_by_official_context(self):
        cfg=json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
        import hashlib, terra_runtime, strategy_bootstrap
        # Production notes.md is agent-authored and may exist; the test must leave it (and fixture notes) unchanged.
        digest=lambda p: hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
        before={p:digest(p) for p in (ROOT/'notes.md',Path(self.root)/'notes.md')}
        with terra_runtime.installed(agent_kit, strategy_bootstrap.load(ROOT,cfg)):
            mind=agent_kit.Mind(self.root,cfg,None,self.box,dict(self.ctx,shop_url=None),[])
            context=mind.context([])
        for required in ['BOOTSTRAP','PAYMENT_PENDING','shop×SKU×reason','forge_tool','UNKNOWN','households also pay tOKRW']:
            self.assertIn(required,context)
        self.assertEqual({p:digest(p) for p in before},before)

if __name__ == '__main__':
    unittest.main()
