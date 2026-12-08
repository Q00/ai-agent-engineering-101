"""Signed synthetic histories only; no real payments, network or generated tool installs."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

import test_reservations as fixtures
from strategy.released_checkouts import archive, release_unpaid
from strategy.reservations import locks, checkout_lock_problem
from strategy.runtime import read_evidence, evidence_diagnostics
from reservation_watch import ReservationWatch, release_candidates
from marketing_agent import offers
from local_support import load_kit


class ReleaseTests(unittest.TestCase):
    setUp=fixtures.ReservationTests.setUp
    write=fixtures.ReservationTests.write
    append_action=fixtures.ReservationTests.append_action
    settle=fixtures.ReservationTests.settle

    def observed(self,at=20900):
        self.raw['observed_at']=self.raw['restock_received_at']=self.data['observed_at']=at
        for u in self.data['units']:u['grade_observed_at']=at
        self.write('state/shop/evidence.json',self.data)
        self.write('state/shop/evidence_raw.json',self.raw)
        return read_evidence(self.root,'shop',at+10)

    def test_unpaid_timeout_releases_real_unit_and_wakes_marketing_without_erasing_signature(self):
        # The deployed four-role loop records analyst decisions before the watcher runs.
        with (self.root/'logs/react.jsonl').open('a') as stream:
            stream.write(json.dumps({'role':'analyst','action':'analyst_cycle',
                                    'result':{'status':'planned','skus':['a']}})+'\n')
        old=deepcopy(self.reservation);original_log=(self.root/'logs/react.jsonl').read_bytes()
        data=self.observed();state,changed,_=ReservationWatch(self.root).tick(data,20910)
        self.assertTrue(changed);self.assertEqual(locks(self.root),{})
        self.assertEqual(next(iter(archive(self.root).values()))['record'],old)
        self.assertEqual(state['released'][0]['state'],'checkout_released_unpaid')
        self.assertFalse(state['released'][0]['signature_revoked'])
        live=read_evidence(self.root,'shop',20910)
        self.assertEqual(live['purchase_reconciliation']['reservation_states']['u1'],'released_unpaid')
        self.assertTrue(all(u['available'] for u in live['units']))
        self.assertIsNone(checkout_lock_problem(self.root,{'unit_id':'u1','order_id':'next'}))
        self.assertIsNotNone(checkout_lock_problem(self.root,{'unit_id':'u1','order_id':'customer-one'}))
        self.assertEqual((self.root/'logs/react.jsonl').read_bytes(),original_log)
        candidates=release_candidates(self.root,{'posts':[]},20910)
        self.assertEqual(len(candidates),1)
        self.assertEqual(release_candidates(self.root,{'posts':[candidates[0]]},20910),[])
        scan={'inventory_at':20910,'clock_at':20910,'clock':{'round':4,'now':20910},
              'inventory':{'round':4,'units':[{'unit':'u1','sku':'a','name':'과자','kind':'food','grade':'C','expires_at':40000}]}}
        self.assertEqual(len(offers(self.root,scan,20910,20910)),1)
        self.assertFalse(ReservationWatch(self.root).tick(live,20911)[1])

    def test_no_release_before_deadline_or_from_stale_or_unverified_projection(self):
        self.assertEqual(release_unpaid(self.root,self.observed(20000),20010),[])
        data=self.observed()
        self.assertEqual(release_unpaid(self.root,data,20961),[])
        self.raw['rpc_balance']['result']=hex(self.data['money']['balance_wei']+1)
        self.write('state/shop/evidence_raw.json',self.raw)
        self.assertEqual(release_unpaid(self.root,data,20910),[],'a stale in-memory proof cannot override changed raw funds')
        self.assertIn('u1',locks(self.root));self.assertEqual(archive(self.root),{})

    def test_three_minute_boundary_requires_observation_after_deadline(self):
        self.assertEqual(release_unpaid(self.root,self.observed(20169),20170),[])
        self.assertIn('u1',locks(self.root))
        self.assertEqual(release_unpaid(self.root,self.observed(20170),20171),['u1'])
        self.assertEqual(len(archive(self.root)),1)

    def slow_scan(self):
        from shop_flow import finish_observation
        self.observed(20900)
        # The whole scan takes 85 seconds; stock really was read near its end.
        self.raw['inventory_observed_at'] = 20980
        for unit in self.data['units']: unit['grade_observed_at'] = 20980
        self.write('state/shop/evidence.json', self.data)
        self.write('state/shop/evidence_raw.json', self.raw)
        self.assertTrue(finish_observation(self.root, {}, 20900, 20985))
        return read_evidence(self.root, 'shop', 20986)

    def test_completed_slow_scan_releases_without_retimestamping_financial_evidence(self):
        data = self.slow_scan()
        self.assertEqual(data['observed_at'], 20900)
        self.assertEqual(data['purchase_reconciliation']['checked_at'], 20900)
        self.assertEqual(release_unpaid(self.root, data, 20986), ['u1'])
        self.assertEqual(json.loads((self.root/'state/shop/evidence_raw.json').read_text())['observed_at'], 20900)

    def test_completed_scan_receipt_expires_and_cannot_override_changed_raw_funds(self):
        data = self.slow_scan()
        self.assertEqual(release_unpaid(self.root, data, 21046), [])
        raw = json.loads((self.root/'state/shop/evidence_raw.json').read_text())
        raw['rpc_balance']['result'] = hex(self.data['money']['balance_wei']+1)
        self.write('state/shop/evidence_raw.json', raw)
        self.assertEqual(release_unpaid(self.root, data, 20986), [])

    def test_completed_scan_still_needs_fresh_stock_and_complete_accounting(self):
        from strategy.released_checkouts import record_completed_scan
        data = self.slow_scan()
        for unit in data['units']: unit['grade_observed_at'] = 20860   # 126 s old; the limit is 120 s
        self.assertEqual(release_unpaid(self.root, data, 20986), [])
        data = self.slow_scan()
        raw = json.loads((self.root/'state/shop/evidence_raw.json').read_text())
        raw['rpc_balance']['result'] = hex(self.data['money']['balance_wei']+1)
        self.write('state/shop/evidence_raw.json', raw)
        record_completed_scan(self.root, 20900, 20985, 20900)
        self.assertEqual(release_unpaid(self.root, data, 20986), [], 'receipt is not payment proof')
        record_completed_scan(self.root, 20900, 21200, 20900)
        self.assertEqual(release_unpaid(self.root, data, 21201), [], 'oldest observation has a hard age bound')

    def test_settled_payment_is_not_released_as_unpaid_after_three_minutes(self):
        self.settle()
        self.assertEqual(release_unpaid(self.root,self.observed(20170),20171),[])
        self.assertEqual(archive(self.root),{})

    def test_archive_first_crash_is_recoverable_and_never_loses_original_jwt(self):
        data=self.observed()
        from strategy.released_checkouts import durable_save
        def crash(path,value):
            if path.name=='reservations.json':raise OSError('synthetic crash')
            return durable_save(path,value)
        with patch('strategy.released_checkouts.durable_save',side_effect=crash):
            with self.assertRaises(OSError):release_unpaid(self.root,data,20910)
        self.assertIn('u1',locks(self.root));self.assertEqual(len(archive(self.root)),1)
        restored=read_evidence(self.root,'shop',20911)
        self.assertIn('purchase_reconciliation',restored)
        self.assertEqual(release_unpaid(self.root,restored,20911),['u1'])

    def test_late_payment_without_settlement_relocks_and_requires_reconciliation(self):
        release_unpaid(self.root,self.observed(),20910)
        self.data['money']['balance_wei']+=100;self.raw['rpc_balance']['result']=hex(self.data['money']['balance_wei'])
        d=self.observed()
        self.assertNotIn('purchase_reconciliation',d)
        self.assertFalse(next(u for u in d['units'] if u['id']=='u1')['available'])
        state,_,notify=ReservationWatch(self.root).tick(d,20910)
        self.assertTrue(notify);self.assertEqual(state['alerts'][0]['state'],'released_checkout_unverified')

    def test_late_old_settlement_is_recognized_after_a_new_checkout(self):
        release_unpaid(self.root,self.observed(),20910)
        kit=load_kit();new_payload=dict(self.payload,id='new-checkout',task='customer-two',iat=20911)
        new_token=kit.mk.jwt_sign(self.key,new_payload)
        new_rec=dict(self.reservation,order_id='customer-two',at=20911,payload=new_payload,checkout_jwt=new_token)
        self.write('state/shop/reservations.json',{'u1':new_rec})
        with (self.root/'.local/wallet-attempts.jsonl').open('a') as stream:
            stream.write(json.dumps({'id':'new','tool':'shop_checkout','request_id':None,'state':'started','at':20911})+'\n')
        with (self.root/'logs/react.jsonl').open('a') as stream:
            stream.write(json.dumps({'action':'shop_checkout','args':{'unit_id':'u1','order_id':'customer-two'},
                'observation':{'ok':True,'result':{'status':'ok','checkout_jwt':new_token,'unit_id':'u1'}}})+'\n')
        d=self.observed(20920)
        self.assertIn('purchase_reconciliation',d)
        self.assertFalse(next(u for u in d['units'] if u['id']=='u1')['available'])
        self.settle()  # Original archived token wins; no second sale inferred.
        d=self.observed(20930)
        self.assertEqual(len(d['sales']),1);self.assertEqual(d['sales'][0]['unit_id'],'u1')
        self.assertEqual(evidence_diagnostics(self.root,'shop',20940),[])
        self.assertEqual(len(archive(self.root)),1)

    def test_corrupt_archive_fails_closed(self):
        release_unpaid(self.root,self.observed(),20910)
        (self.root/'.local/released-checkouts.json').write_text('{broken')
        self.assertIsNotNone(checkout_lock_problem(self.root,{'unit_id':'u1','order_id':'new'}))
        d=read_evidence(self.root,'shop',20910)
        self.assertFalse(any(u['available'] for u in d['units']))
