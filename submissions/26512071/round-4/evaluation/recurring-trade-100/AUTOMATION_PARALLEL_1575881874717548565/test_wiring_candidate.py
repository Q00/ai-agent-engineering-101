"""Candidate WIRING tests: the four candidate/ sources are imported (paths asserted) and exercised through the ACTUAL
market_runtime.installed() DeskToolbox.call / GuardMind.context classes. Official fetchers are PATCHED with fixture
bytes and the executor is a spy: every positive here is fixture plumbing, NOT an official market-tool success."""
from contextlib import ExitStack, contextmanager
import json
from pathlib import Path
import re
import sys
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

STAGE = Path(__file__).resolve().parent
CAND = STAGE / 'candidate'
NAMES = ('recurring_trade_runtime', 'market_runtime', 'conditional_restock', 'demand_facts')
sys.path.insert(0, str(STAGE))
import test_scope_amendment as T                    # noqa: E402  (sets ROOT paths)
for _n in NAMES:                                    # candidate first, even if a root copy was imported by fixtures
    sys.modules.pop(_n, None)
sys.path.insert(0, str(CAND))
import recurring_trade_runtime as rt                # noqa: E402
import market_runtime as mr                         # noqa: E402
import conditional_restock as cr                    # noqa: E402
import demand_facts as df                           # noqa: E402
import test_owned_integration as TO                 # noqa: E402
import scope_amendment_guard as sa                  # noqa: E402
import owned_integration as oi                      # noqa: E402
import recurring_trade_guard as rg                  # noqa: E402

SCOPE = rt.SCOPE_TOOL
ev = lambda frm, text: SimpleNamespace(kind='human', frm=frm, text=text)


class Imports(unittest.TestCase):
    def test_candidate_paths_and_constants(self):
        for m in (rt, mr, cr, df):
            self.assertEqual(Path(m.__file__).resolve().parent, CAND.resolve(), m.__name__)
        self.assertEqual(SCOPE, sa.NEW_TOOL)
        self.assertEqual(oi.LEASE, rt.LEASE)
        self.assertEqual(cr.ELIGIBLE_SKUS, rg.ELIGIBLE_SKUS)            # 3-SKU approval unchanged
        self.assertEqual(cr.MAX_CREDITS * rg.CREDIT_WEI, rg.CAP_WEI)


class Wiring(TO.Owned):
    def setUp(self):
        super().setUp()
        self.pins = dict(init_id=self.init_id, record_sha256=self.mig['record_sha256'], approved_tool_sha256=[T.NEW_SHA])
        self.anchor = True
        for p in (patch.object(rt, 'scope_anchor', lambda root: self.pins if self.anchor else None),
                  patch.object(rt, 'scope_ledger', lambda root, a: self.ledger),
                  patch.object(rt, '_legacy_status', lambda root: dict(activated=True, gas_reserve_credits=5, skus={},
                                                                       remaining_wei='999', unresolved=False))):
            p.start()
            self.addCleanup(p.stop)

    @contextmanager
    def installed(self):
        """ACTUAL installed() classes; only the next-in-MRO base call/context are spied (MRO preserved)."""
        import agent_kit as kit
        with ExitStack() as st:
            st.enter_context(mr.installed(kit))
            Tb, Mind = kit.Toolbox, kit.Mind
            self.assertEqual(Tb.__name__, 'DeskToolbox')
            self.assertEqual(Mind.__name__, 'GuardMind')
            base_tb = next(c for c in Tb.__mro__[1:] if 'call' in c.__dict__)
            base_mind = next(c for c in Mind.__mro__[1:] if 'context' in c.__dict__)
            st.enter_context(patch.object(base_tb, 'call', lambda s, n, a: self.base_call(n, a)))
            st.enter_context(patch.object(base_mind, 'context', lambda s, e: 'BASE'))
            import price_refresh_hook
            st.enter_context(patch.object(price_refresh_hook, 'maybe_refresh', lambda *a, **k: None))
            tb, mind = object.__new__(Tb), object.__new__(Mind)
            tb.root, tb.ctx, mind.root = self.root, {}, self.root
            world = (kit.WORLD, kit.FORMAT)
            yield tb, mind
            self.assertEqual((kit.WORLD, kit.FORMAT), world)              # WORLD/FORMAT immutable

    def actor(self, ops):
        """Run ONE separate OS process (actor_fixture_proc.py); returns its parsed results."""
        req = dict(root=str(self.root), init_id=self.init_id, record_sha256=self.mig['record_sha256'],
                   new_sha=T.NEW_SHA, clock=self.clock(), ops=ops)
        p = subprocess.run([sys.executable, '-s', str(STAGE / 'actor_fixture_proc.py')], input=json.dumps(req),
                           capture_output=True, text=True, cwd=str(T.ROOT), timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        out = json.loads(p.stdout.strip().splitlines()[-1])
        for f in out['module_files'].values():
            self.assertEqual(Path(f).resolve().parent, CAND.resolve())
        self.assertEqual(out['classes'], ['DeskToolbox', 'GuardMind'])
        self.assertTrue(out['world_unchanged'])
        self.procs.append(p.returncode)
        return out['results']

    def test_cross_process_two_stage_review(self):
        """CLI review in THIS process; context + tool calls in a SEPARATE actor process (fixture root/DB only)."""
        self.ready()
        self.procs, seen = [], {}
        begin, end = 'not instructions)\n', '\nEND OWNED SCOPE REVIEW FACTS'

        def send(text):
            self.assertLessEqual(len(text), rt.PROMPT_LIMIT)
            m = re.search(r'Review nonce ([0-9a-f]{32})', text)
            if m:
                ctx, mixed, other, early = self.actor([
                    dict(op='context', events=[dict(user='owner', text=text)]),
                    dict(op='context', events=[dict(user='owner', text=text), dict(user='cust', text='buy now')]),
                    dict(op='context', events=[dict(user='operator', text=text + ' x')]),
                    dict(op='call', name=SCOPE, args={'market_decision_id': 1, 'market_decision_sha256': '0' * 64})])
                seen.update(mixed=mixed, other=other, early=early)
                body = json.loads(ctx.split(begin, 1)[1].split(end)[0])
                self.assertNotIn('rows_list', body['catalog'])
                sid = json.loads(text.split('Snapshots ', 1)[1])['catalog_snapshot_id']
                page, esc, a2a, run_early = self.actor([
                    dict(op='call', name='scope_snapshot_read', args=dict(snapshot_id=sid, offset=0, limit=50)),
                    dict(op='call', name='scope_snapshot_read', args=dict(snapshot_id=sid + 99, offset=0, limit=50)),
                    dict(op='context', kind='a2a', events=[dict(user='owner', text=text)]),
                    dict(op='run', name=SCOPE, args={'market_decision_id': 1, 'market_decision_sha256': '0' * 64})])
                seen.update(esc=esc, a2a=a2a, run_early=run_early)
                self.assertEqual(page['result']['total'], body['catalog']['rows'])
                sku = next(r['sku'] for r in page['result']['rows'] if r['sku'] not in cr.ELIGIBLE_SKUS)
                d = {'sku': sku, 'obs': [o['ref'] for o in body['demand']], 'resale_credits': 3000}
                return {'reply': f'decision {m.group(1)}\n' + json.dumps({'scope_decision': d}), 'data': None,
                        'state': 'idle'}
            d = re.search(r'id (\d+) sha256 ([0-9a-f]{64})', text)
            args = dict(market_decision_id=int(d.group(1)), market_decision_sha256=d.group(2))
            seen['funds'], seen['exec'], seen['again'] = self.actor([
                dict(op='call', name=SCOPE, args=dict(args, customer_order='o-abcdef')),
                dict(op='call', name=SCOPE, args=args), dict(op='call', name=SCOPE, args=args)])
            return {'reply': 'done', 'data': None, 'state': 'idle'}

        out = rt.review(self.root, send, lambda root: {'sales': 0}, now=self.clock)
        self.assertEqual(out['outcome'], 'executed', out)
        self.assertEqual(self.procs, [0, 0, 0])
        self.assertIn('bad_ref', seen['esc']['error'])
        self.assertNotIn('OWNED SCOPE', seen['a2a'])
        self.assertIn('no owned decided review', seen['run_early']['error'])          # direct run before grant
        for k in ('mixed', 'other'):                                     # mixed / altered -> no injection
            self.assertNotIn('OWNED SCOPE', seen[k], k)
        self.assertIn('no owned decided review', seen['early']['error'])   # pay before decision refused
        self.assertIn('customer_funds_trigger', seen['funds']['error'])
        self.assertTrue(seen['exec']['ok'], seen['exec'])
        self.assertEqual(seen['exec']['scope_registration']['status'], 'HOLD')        # no same-quote proof
        self.assertIn('scope_precheck:', seen['again']['error'])          # one admission
        calls = [json.loads(x) for x in (self.root / 'actor_calls.jsonl').read_text().splitlines()]
        self.assertEqual([c[0] for c in calls], [sa.NEW_TOOL])
        self.assertEqual(out['execution']['registration']['reason'], 'same_quote_proof_missing')
        d, _, _ = self.ledger.read_decision(out['decision']['id'], out['decision']['sha256'], self.clock())
        self.assertEqual(d['conditions'], {'grade': None, 'max_credits': None, 'min_life_s': None})   # null kept
        for n in (rt.LEASE, rt.SCOPE_BRIDGE, rt.SCOPE_EXEC_USED):
            self.assertFalse((self.root / n).exists(), n)

    def test_legacy_review_denied_during_scope_review(self):
        self.ready()
        seen = {}

        def send(text):
            seen['legacy'] = rt._legacy_review(self.root, self.fail, self.fail)
            seen['bridge'] = json.loads((self.root / rt.SCOPE_BRIDGE).read_text())
            return {'reply': 'HOLD'}
        out = rt.review(self.root, send, lambda root: {}, now=self.clock)
        self.assertEqual(seen['legacy']['outcome'], 'concurrent_review_denied')       # one fixed lease
        self.assertEqual(seen['bridge']['stage'], 'awaiting_decision')
        self.assertEqual(out['outcome'], 'model_declined_or_invalid_decision')

    def test_final_reply_without_nonce_never_decides_or_pays(self):
        with self.installed() as (tb, mind):
            out = rt.review(self.root, lambda text: {'text': TO.reply('f' * 32)}, lambda root: {}, now=self.clock)
        self.assertEqual(out['outcome'], 'model_declined_or_invalid_decision')
        self.assertEqual(self.calls, [])

    def test_no_anchor_is_legacy_path(self):
        self.anchor = False
        with self.installed() as (tb, mind):
            self.assertEqual(tb.run(SCOPE, 'call', {'execute': True})['error'], 'scope_not_activated')
            self.assertEqual(tb.call(rg.TOOL, {'execute': False}), {'ok': True, 'tool': rg.TOOL})   # old route
            self.assertEqual(mind.context([ev('operator', 'x')]).count('OWNED SCOPE'), 0)
        self.assertEqual(self.calls, [(rg.TOOL, {'execute': False})])
        seen = []
        with patch.object(rt, '_legacy_review', lambda *a: seen.append(a) or {'outcome': 'legacy'}):
            self.assertEqual(rt.review(self.root, 1, 2, 3, 4), {'outcome': 'legacy'})
        self.assertEqual(seen, [(self.root, 1, 2, 3, 4)])
        self.assertEqual(rt.active_note(self.root), rt._legacy_active_note(self.root))

    def test_status_and_note_use_global_snapshot(self):
        g = self.ledger.global_snapshot()
        st = rt.status(self.root)
        self.assertEqual((st['remaining_wei'], st['lifetime_view']), (str(g['remaining_wei']), 'global_both_routes'))
        self.assertIn(str(g['remaining_wei']), rt.active_note(self.root))

    def test_same_db_and_wrong_init_refused(self):
        self.assertEqual(self.ledger.base.path, rg.RecurringLedger(self.root).path)
        with self.assertRaises(Exception):
            oi.OwnedLedger(self.root, 'wrong-init').global_snapshot()

    def test_signer_original_factory_no_recursion(self):
        calls = []
        class Orig(T.kit.Signer):
            def __new__(cls, keys, root):
                calls.append('orig')
                return 'orig'
        spy = lambda g, o: Orig
        with patch.object(rt, '_legacy_signer', spy):
            self.anchor = False
            self.assertEqual(rt.signer(T.kit.Signer, T.kit.Signer)({}, self.root), 'orig')
            self.anchor = True                                         # anchor but no recurring activation
            with patch.object(rt, 'load_activation', lambda root: None):
                self.assertEqual(rt.signer(T.kit.Signer, T.kit.Signer)({}, self.root), 'orig')
        self.assertEqual(calls, ['orig', 'orig'])
        self.assertRaises(oi.Refused, oi.runtime_signer_candidate, T.kit.Signer, T.kit.Signer, rt._scope_pins,
                          original_signer=rt.signer)


class RealMRO(Wiring):
    """Actual candidate installed() classes; MemoryToolbox.call and SDK Toolbox.call UNPATCHED; only the terminal
    SDK Toolbox.run is a spy. Regression for the parent-reproduced double admission (PARENT_REAL_MRO_RED.md)."""

    def drive(self, sdk_ok):
        import agent_kit as kit
        import ops_memory
        import price_refresh_hook
        self.ready()
        sdk_calls, seen = [], {}

        def sdk_run(s, name, mode, args=None, d=None):
            sdk_calls.append((name, mode))
            return {'ok': sdk_ok, 'result': {'state': 'SETTLED' if sdk_ok else 'FAILED',
                                             'market_decision_sha256': (args or {}).get('market_decision_sha256')}}
        with ExitStack() as st:
            st.enter_context(mr.installed(kit))
            Tb = kit.Toolbox
            sdk = next(c for c in Tb.__mro__ if c.__module__ == 'agent_kit' and c.__qualname__ == 'Toolbox')
            self.assertIn('MemoryToolbox', [c.__name__ for c in Tb.__mro__])
            st.enter_context(patch.object(sdk, 'run', sdk_run))
            st.enter_context(patch.object(price_refresh_hook, 'maybe_refresh', lambda *a, **k: None))
            tb = object.__new__(Tb)
            tb.root, tb.ctx, tb.tools, tb.stats, tb.dir = self.root, {'signer': type('Sig', (), {'test_capabilities': staticmethod(lambda on: __import__('contextlib').nullcontext())})()}, {}, {}, self.root / 'tb'
            tb.dir.mkdir(exist_ok=True)
            tb.ops_memory = ops_memory.OpsMemory(self.root)

            def send(text):
                m = re.search(r'Review nonce ([0-9a-f]{32})', text)
                if m:
                    snaps = json.loads(text.split('Snapshots ', 1)[1])
                    seen['pre_run'] = tb.run(SCOPE, 'call', {'market_decision_id': 1,
                                                             'market_decision_sha256': '0' * 64})
                    cat = tb.call('scope_snapshot_read', dict(snapshot_id=snaps['catalog_snapshot_id'], limit=50))
                    dem = tb.call('scope_snapshot_read', dict(snapshot_id=snaps['demand_snapshot_id'], limit=50))
                    sku = next(r['sku'] for r in cat['result']['rows'] if r['sku'] not in cr.ELIGIBLE_SKUS)
                    d = {'sku': sku, 'obs': [o['ref'] for o in dem['result']['rows']], 'resale_credits': 3000}
                    return {'reply': f'decision {m.group(1)}\n' + json.dumps({'scope_decision': d})}
                d = re.search(r'id (\d+) sha256 ([0-9a-f]{64})', text)
                args = dict(market_decision_id=int(d.group(1)), market_decision_sha256=d.group(2))
                seen['call'] = tb.call(SCOPE, args)
                seen['again'] = tb.call(SCOPE, args)
                seen['run'] = tb.run(SCOPE, 'call', args)
                return {'reply': 'done'}
            out = rt.review(self.root, send, lambda root: {}, now=self.clock)
        return out, seen, sdk_calls, tb

    def test_call_through_real_sdk_admits_once_and_runs_sdk_once(self):
        out, seen, sdk_calls, tb = self.drive(True)
        self.assertIn('no owned decided review', seen['pre_run']['error'])
        self.assertTrue(seen['call']['ok'], seen['call'])
        self.assertEqual(sdk_calls, [(SCOPE, 'call')])                    # one SDK executor delegate
        for k in ('again', 'run'):
            self.assertIn('scope_precheck:', seen[k]['error'], k)          # one admission; .run stays guarded
        self.assertEqual(tb.stats[SCOPE]['uses'], 2)                       # SDK.call stats path really ran
        self.assertEqual(out['outcome'], 'executed')

    def test_failed_execution_is_not_reported_executed(self):
        out, seen, sdk_calls, tb = self.drive(False)
        self.assertEqual(sdk_calls, [(SCOPE, 'call')])
        self.assertFalse(seen['call']['ok'])
        self.assertEqual(out['outcome'], 'execution_failed')


for _n in [n for n in vars(Wiring) if n.startswith('test_')]:
    setattr(RealMRO, _n, None)   # run only RealMRO's own tests


class Migration2(T.Base):
    def test_migration_2_same_db_appends_binding_preserves_spend(self):
        import scope_apply as sap
        g0 = self.amend.global_snapshot()
        r = sap.migrate_owned_binding(self.root, self.init_id, self.mig['record_sha256'])
        self.assertTrue(r['applied'])
        self.assertEqual(r['global_before'], r['global_after'])
        con = self.amend.connect()
        try:
            names = {n for (n,) in con.execute("select name from sqlite_master where type in ('table','trigger')")}
        finally:
            con.close()
        self.assertTrue({'owned_invocations', 'owned_invocations_no_update', 'owned_invocations_no_delete',
                         'market_decisions_owned_binding'} <= names)
        self.assertNotIn('market_decisions_official_pending', names)
        self.assertEqual(self.amend.global_snapshot()['remaining_wei'], g0['remaining_wei'])
        self.assertRaises(sa.GuardRejected, sap.migrate_owned_binding, self.root, self.init_id,
                          self.mig['record_sha256'])                    # never re-applied
        self.assertRaises(Exception, sap.migrate_owned_binding, self.root, 'wrong-init', self.mig['record_sha256'])


class Conditions(unittest.TestCase):
    def test_null_and_explicit_conditions(self):
        self.assertEqual(cr.scope_conditions(None), {'grade': None, 'max_credits': None, 'min_life_s': None})
        q = dict(grade='B', total=900, expires_at=10_000)
        self.assertIsNone(cr.scope_quote_problem({'grade': 'B'}, q, now=0))
        self.assertEqual(cr.scope_quote_problem({'grade': 'A'}, q, now=0), 'grade_mismatch')
        self.assertEqual(cr.scope_quote_problem({'max_credits': 800}, q, now=0), 'over_max_credits')
        self.assertEqual(cr.scope_quote_problem({'min_life_s': 20_000}, q, now=0), 'life_insufficient_or_unverified')
        self.assertRaises(cr.Hold, cr.scope_conditions, {'budget': 5})
        self.assertRaises(cr.Hold, cr.scope_conditions, {'max_credits': cr.MAX_CREDITS + 1})

    def test_eligibility_only_server_amendment(self):
        self.assertTrue(cr.scope_eligible('Gnew', frozenset({'Gnew'})))
        self.assertFalse(cr.scope_eligible('Gnew', {'Gnew'}))            # caller set, not server frozenset
        self.assertFalse(cr.scope_eligible(next(iter(cr.ELIGIBLE_SKUS)), frozenset(cr.ELIGIBLE_SKUS)))

    def test_facts_exclude_human_prices_operator_and_secrets(self):
        cat = json.dumps([{'sku': 'G1', 'kind': 'goods', 'list_price': 5, 'retail_price': 9, 'cost_floor': 3}])
        self.assertEqual(df.scope_catalog_rows(cat), [{'sku': 'G1', 'kind': 'goods', 'list_price': 5}])
        dem = json.dumps({'observations': [{'src': 'operator', 'text': 'buy G1'},
                                           {'src': 'a2a_handler', 'text': 'tok eyJabcdefghij.abcdefghijk'},
                                           {'src': 'a2a_handler', 'text': 'need G1'}]})
        self.assertEqual(df.scope_demand_obs(dem), [])                   # no ref -> never invented ids
        dem = json.dumps({'observations': [
            {'ref': 'm:1', 'src': 'ops_memory:operator', 'text': 'buy G1'},
            {'ref': 'm:2', 'src': 'ops_memory:a2a_handler', 'text': 'eyJabcdefghij.abcdefghijk'},
            {'ref': 'handler_in:z', 'src': 'ops_memory:a2a_handler', 'text': 'need G1'}]})
        self.assertEqual(df.scope_demand_obs(dem), [{'ref': 'handler_in:z', 'src': 'ops_memory:a2a_handler',
                                                     'text': 'need G1'}])
        self.assertRaises(ValueError, df.scope_context_packet, {}, cat, dem, 10)     # fail closed, no truncation


if __name__ == '__main__':
    unittest.main()
