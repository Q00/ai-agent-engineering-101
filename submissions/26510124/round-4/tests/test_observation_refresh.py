"""Synthetic local observations only: no models, network, wallets or trades."""
import hashlib
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from local_support import offline_context
from observation_refresh import ObservationRefresh, cadence, observation_age
from role_runtime import SharedToolbox
from strategy.observations import clock_window
from strategy.runtime import inventory_analysis, policy, purchase_policy_problem, evidence_diagnostics
from test_operations import evidence, write_evidence
from test_evidence_guard import LOGIC, PERM


class AnalysisDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.now = 20000
        self.data = evidence(self.now)
        self.data.update(catalog={}, errors=[])
        self.cfg = policy()['shop']

    def test_successful_analysis_byte_equivalent_to_prechange(self):
        # Captured from commit 04c1e46 using the existing fixture at fixed time.
        cfg=json.loads(json.dumps(self.cfg));cfg['sales_first'].update(max_total_spend_credits=50000,max_distinct_skus=3)
        result = inventory_analysis(evidence(20000), cfg, 20000)
        self.assertEqual(hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
                         '284dcba6b2384e32f470acce7f17e135304df049be21b88b17bd7b0a9bfe256a')

    def blocked(self, data, code):
        result = inventory_analysis(data, self.cfg, self.now)
        self.assertEqual(result['status'], 'unavailable')
        self.assertEqual(result['code'], code)
        for key in ('max_new_stock_cost_credits','max_supply_total_credits','max_units_per_run'):
            self.assertEqual(result[key], 0)
        context = {'inventory_analysis': result, 'workflow': {'restock_allowed': True}}
        self.assertIn('blocked', purchase_policy_problem({'sku':'b','qty':1,'request_id':'test'}, context))
        # Even a caller accidentally changing only status cannot bypass zero caps.
        context['inventory_analysis'] = dict(result, status='advisory')
        self.assertIn('blocked', purchase_policy_problem({'sku':'b','qty':1,'request_id':'test'}, context))
        return result

    def test_missing_and_stale_grade_observations_are_distinct(self):
        self.blocked(None, 'observations_unavailable')
        self.data['units'][0]['grade_observed_at'] -= 138
        self.blocked(self.data, 'stale_grade')
        with tempfile.TemporaryDirectory() as tmp:
            write_evidence(tmp, self.data)
            problems = evidence_diagnostics(Path(tmp), 'shop', self.now)
        self.assertTrue(any(s.startswith('freshness:') for s in problems), problems)
        self.assertNotIn('repair the writer', str(problems))

    def test_past_schedule_requires_refresh_not_claim_of_closed_market(self):
        self.data['next_supply_at'] = self.now-1
        self.blocked(self.data, 'supply_schedule_stale')
        self.data['next_supply_at'] = None
        self.blocked(self.data, 'supply_schedule_unverified')

    def test_open_window_with_past_opening_stays_usable_and_offset_applied_once(self):
        clock, window = clock_window({'round':4,'now':self.now-742,'opens_at':self.now-742-10,
                                      'closes_at':self.now-742+170,'open':True},self.now,self.now)
        self.data.update(market_clock=clock,supply_window=window,next_supply_at=self.now-10)
        result = inventory_analysis(self.data, self.cfg, self.now)
        self.assertEqual(result['status'], 'advisory')

    def test_malformed_values_do_not_leak_to_diagnostics(self):
        self.data['units'][0]['kind'] = 'secret-token-fixture'
        result = self.blocked(self.data, 'invalid_observation')
        self.assertIn('ValueError', result['detail'])
        self.assertNotIn('secret-token-fixture', str(result))
        del self.data['units']
        self.assertIn('KeyError', self.blocked(self.data, 'invalid_observation')['detail'])

    def test_wholesale_schedule_cannot_block_sale_but_grade_and_fees_still_do(self):
        self.data['next_supply_at']=self.now-1
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);write_evidence(root,self.data)
            self.assertEqual(evidence_diagnostics(root,'shop',self.now,purpose='sale'),[])
            self.assertTrue(evidence_diagnostics(root,'shop',self.now))
            self.data['units'][0]['grade_observed_at']-=121
            write_evidence(root,self.data)
            self.assertTrue(any(x.startswith('freshness:') for x in evidence_diagnostics(root,'shop',self.now,purpose='sale')))
            self.data['units'][0]['grade_observed_at']=self.now
            del self.data['fees']['seller_fixed'];write_evidence(root,self.data)
            self.assertTrue(any(x.startswith('fields:') for x in evidence_diagnostics(root,'shop',self.now,purpose='sale')))


class RefreshTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 20000.
        self.mono = 100.
        self.shared = SharedToolbox(self.root, offline_context())
        folder = self.root/'tools/shop_evidence'; folder.mkdir()
        # JSON scalar/list values are also supported by the kit's permission parser.
        permission = 'name: shop_evidence\npermission:\n'+''.join('  '+k+': '+json.dumps(v)+'\n' for k,v in PERM.items())
        for name, text in {'logic.py':LOGIC,'test.py':'# synthetic test fixture', 'permission.yml':permission}.items():
            (folder/name).write_text(text)
        (folder/'forge.json').write_text(json.dumps({'sha256':{
            name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in ('logic.py','test.py','permission.yml')}}))
        self.shared.load()
        self.owner = SimpleNamespace(root=self.root,toolbox=self.shared,
            minds={'shop':SimpleNamespace(pending={})},wake_role=Mock())
        self.worker = ObservationRefresh(self.owner,lambda:self.now,lambda:self.mono)
        self.data = self.snapshot(self.now-100)
        self.calls = []

    def snapshot(self, at):
        data = evidence(at); data.update(errors=[], catalog={})
        clock, window = clock_window({'round':4,'now':at-742,'opens_at':20000-742,
                                     'closes_at':20180-742,'open':20000<=at<20180},at,at)
        data.update(market_clock=clock,supply_window=window,next_supply_at=20000)
        return data

    def invoke(self, name, args):
        self.calls.append(name)
        self.assertEqual(name, 'shop_evidence')
        self.data = self.snapshot(self.now)
        return {'ok':True,'result':{'status':'fixture'}}

    def tick(self):
        with patch('observation_refresh.read_evidence',side_effect=lambda *a:self.data), \
             patch('background_observation.refresh', side_effect=lambda shared:self.invoke('shop_evidence',{})):
            return self.worker.tick()

    def test_model_timeout_does_not_stop_freshness_during_window(self):
        # No model is provided. Real RoleToolbox + independent admission still run.
        self.owner.minds['shop'].raw_model = SimpleNamespace(health={'state':'backoff','retry_after':self.now+9999})
        for elapsed in range(0,180,5):
            self.now=20000+elapsed; self.mono=100+elapsed
            self.tick()
            self.assertLessEqual(observation_age(self.data,self.now),25)
        self.assertEqual(self.calls,['shop_evidence']*12)
        self.assertEqual(self.owner.wake_role.call_args.args,('inventory',))
        self.assertFalse((self.root/'logs/react.jsonl').exists())
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())

    def test_lead_time_far_future_and_expired_schedule(self):
        reconciled=dict(self.snapshot(19600),purchase_reconciliation={'checked_at':19600})
        self.assertEqual(cadence(reconciled,19600),(15,'saleable_stock'))
        # 2026-12-01: a checkout reserved the last free unit, the observation no longer reconciled, and with
        # nothing saleable the next read was five minutes away. Unreconciled stock is re-read at once.
        held=dict(reconciled,units=[dict(u,available=False) for u in reconciled['units']])
        self.assertEqual(cadence(held,19600),(300,'background'))
        held.pop('purchase_reconciliation');self.assertEqual(cadence(held,19600),(15,'unreconciled'))
        self.assertEqual(cadence(self.snapshot(19600),19600),(15,'unreconciled'))
        self.assertEqual(cadence(dict(self.snapshot(19600),units=[]),19600),(300,'background'))
        self.assertEqual(cadence(dict(self.snapshot(19940),units=[]),19940),(25,'supply_window'))
        self.assertEqual(cadence(dict(self.snapshot(20180),units=[]),20180),(60,'schedule_refresh'))

    def test_pending_customer_and_busy_lock_defer_without_invocation(self):
        self.data=self.snapshot(self.now)
        self.owner.minds['shop'].pending['customer']=SimpleNamespace(done=threading.Event())
        self.assertEqual(self.tick()['reason'],'customer_pending')
        self.owner.minds['shop'].pending.clear()
        # Plain Lock emulates ownership by another thread for this nonblocking path.
        self.shared.execution_lock=threading.Lock()
        with self.shared.execution_lock:self.assertEqual(self.tick()['reason'],'tool_busy')
        self.assertEqual(self.calls,[])

    def test_stale_customer_is_not_starved_and_slow_accounting_keeps_real_grade_time(self):
        self.owner.minds['shop'].pending['customer']=SimpleNamespace(done=threading.Event())
        self.assertEqual(self.tick()['status'],'refreshed')
        # Snapshot starts 40 seconds ago; actual final inventory GET just completed.
        self.data['observed_at']=self.now-40
        self.assertEqual(observation_age(self.data,self.now),0)
        self.assertEqual(self.owner.wake_role.call_args.args,('inventory',))

    def test_failed_reader_backoff_and_no_false_success(self):
        self.invoke=lambda *a:{'ok':True}  # no refreshed file despite wrapper success
        self.assertEqual(self.tick()['status'],'failed')
        self.mono+=29; self.assertIsNone(self.tick())
        self.mono+=1; self.assertEqual(self.tick()['retry_after_seconds'],60)
        self.assertIsNone(self.worker.last_success)
        self.owner.wake_role.assert_not_called()

    def test_a_read_that_collided_with_our_own_purchase_is_repeated_at_once_but_only_once(self):
        ok=self.invoke
        self.invoke=lambda *a:{'ok':False,'error':'observation_conflict_retry'}
        self.assertEqual(self.tick()['retry_after_seconds'],3)
        self.mono+=2; self.assertIsNone(self.tick())
        self.mono+=1; self.assertEqual(self.tick()['retry_after_seconds'],30,'a second conflict in a row backs off as before')
        self.mono+=30; self.assertEqual(self.tick()['retry_after_seconds'],3,'the allowance returns after an ordinary failure')
        self.invoke=ok; self.mono+=3; self.now+=40
        self.assertEqual(self.tick()['status'],'refreshed'); self.assertFalse(self.worker.conflict)

    def test_slow_empty_scan_uses_final_inventory_get_without_retiming_accounting(self):
        data={'observed_at':self.now-90,'inventory_observed_at':self.now-3,'units':[],
              'purchase_reconciliation':{'checked_at':self.now-90},
              'money':{'pending_outgoing_wei':0},'errors':[],'service':{'unresolved':[]}}
        self.assertEqual(observation_age(data,self.now),3)
        self.assertEqual(data['observed_at'],self.now-90)
        for change in ('proof','pending','incident','expired','future','missing','stock'):
            d=json.loads(json.dumps(data))
            if change=='proof':d['purchase_reconciliation']['checked_at']-=1
            if change=='pending':d['money']['pending_outgoing_wei']=1
            if change=='incident':d['service']['unresolved']=['unsettled']
            if change=='expired':d['observed_at']=self.now-301;d['purchase_reconciliation']['checked_at']=d['observed_at']
            if change=='future':d['inventory_observed_at']=self.now+1
            if change=='missing':d.pop('inventory_observed_at')
            if change=='stock':d['units']=[{'available':True,'grade_observed_at':self.now-61}]
            self.assertGreater(observation_age(d,self.now),60,change)

    def test_completed_scan_runs_reservation_watcher_under_lock_and_wakes_marketing(self):
        watcher = self.owner.reservation_watch = Mock()
        def checked(data, now):
            self.assertTrue(self.shared.execution_lock._is_owned())
            return {'released': [{'unit_id': 'fixture'}]}, True, False
        watcher.tick.side_effect = checked
        self.assertEqual(self.tick()['status'], 'refreshed')
        watcher.tick.assert_called_once()
        self.assertIn((('marketing',),), self.owner.wake_role.call_args_list)

    def test_missing_modified_or_privileged_reader_cannot_run(self):
        tool=self.shared.tools['shop_evidence']
        self.assertTrue(self.worker.admitted(tool))
        for field,value in [('wallet',['pay']),('exec',['sh']),('write',['state/shop/purchases.json'])]:
            self.assertFalse(self.worker.admitted(dict(tool,perm=dict(PERM,**{field:value}))))
        (tool['dir']/'logic.py').write_text(LOGIC+'\n# changed outside forge')
        self.assertEqual(self.tick()['reason'],'reader_not_verified')
        self.assertEqual(self.calls,[])
        self.mono+=60; self.shared.tools.clear()
        self.assertEqual(self.tick()['reason'],'reader_not_verified')

    def test_independent_contract_failure_blocks_even_with_intact_hashes(self):
        with patch.object(self.shared.evidence_guard,'installed',return_value={'passed':False}):
            self.assertEqual(self.tick()['reason'],'reader_not_verified')
        self.assertEqual(self.calls,[])


if __name__ == '__main__': unittest.main()
