"""Reservation lifecycle checks without market requests or signed-token revocation."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from reservation_watch import create_hold, blocked, customer_key, lifecycle, ReservationWatch, release_candidates
from strategy.reservations import checkout_lock_problem
from marketing_agent import offers, proposal
from role_runtime import SharedToolbox, RoleToolbox, MultiRoleMind, kit
from local_support import ROOT, offline_context
from test_roles import FixtureModel
import test_reservations
import test_purchased


class WatchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.event=kit.Event('a2a','buyer','쌀 잠깐 예약해 주세요',task='conversation-1')
        self.data={'observed_at':1000,'units':[{'id':'u','sku':'RICE','grade':'B','available':True,'grade_observed_at':1000}]}
        self.context={'calculated_terms':[{'unit_id':'u','price_floor':1234}]}
        self.scan={'inventory_at':1181,'clock_at':1181,'clock':{'round':4,'now':1181},
            'inventory':{'round':4,'units':[{'unit':'u','sku':'RICE','name':'쌀','kind':'food','grade':'B','expires_at':50000}]}}

    def put(self,name,data):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data));return p

    def hold(self):return create_hold(self.root,self.event,'u',self.data,self.context,1000)

    def test_inquiry_never_reserves_and_repeated_hold_does_not_extend_deadline(self):
        self.event.text='쌀 얼마예요?'
        with self.assertRaises(ValueError):self.hold()
        self.assertFalse((self.root/'.local/soft-holds.json').exists())
        self.event.text='쌀 예약해 주세요';first=self.hold()
        again=kit.Event('a2a','buyer','예약해 주세요',task='conversation-1')
        new=create_hold(self.root,again,'u',self.data,self.context,1020)
        self.assertEqual(first,new);self.assertEqual(new['expires'],1180)
        self.assertTrue(blocked(self.root,'u',now=1179))
        self.assertFalse(blocked(self.root,'u',customer_key(again),1179))
        self.assertFalse(blocked(self.root,'u',now=1180))
        self.assertTrue(blocked(self.root,'u',now=900),'backward clock must not prove expiry')

    def test_signed_or_uncertain_checkout_never_releases_with_soft_timer(self):
        self.hold();path=self.put('state/shop/reservations.json',{'u':{'state':'reserving','sku':'RICE','at':1000}})
        before=path.read_bytes()
        state=lifecycle(self.root,now=5000)
        self.assertEqual(state['units'][0]['state'],'stalled_checkout_unverified')
        self.assertFalse(state['released']);self.assertFalse(state['units'][0]['auto_release'])
        self.assertTrue(checkout_lock_problem(self.root,{'unit_id':'u','order_id':'other'}))
        self.assertEqual(path.read_bytes(),before)
        with self.assertRaises(ValueError):self.hold()
        self.assertEqual(offers(self.root,self.scan,1181,1181),[])

    def test_expired_hold_reappears_in_marketing_only_with_fresh_stock_and_once(self):
        hold=self.hold()
        early=deepcopy(self.scan);early.update(inventory_at=1100,clock_at=1100)
        self.assertEqual(offers(self.root,early,1100,1100),[])
        self.assertEqual(len(offers(self.root,self.scan,1181,1181)),1)
        journal={'posts':[],'calls':[]}
        released=release_candidates(self.root,journal,1181);self.assertEqual(released[0]['release_id'],hold['id'])
        choice={'unit_id':'u','thread':None,'release_id':hold['id']}
        body,record=proposal(self.root,self.scan,choice,journal,1181,1181,'fixture-shop')
        self.assertTrue(body['text'].startswith('쌀 B'),body['text']);self.assertLessEqual(len(body['text']),160)
        self.assertEqual(record['release_id'],hold['id'])
        journal['posts'].append(record)
        self.assertEqual(release_candidates(self.root,journal,1182),[])
        self.assertEqual(offers(self.root,self.scan,1300,1181),[],'old stock never becomes a current offer')

    def test_release_notice_retains_cooldown_and_revalidates_new_checkout(self):
        hold=self.hold();choice={'unit_id':'u','thread':None,'release_id':hold['id']}
        with self.assertRaises(ValueError):
            proposal(self.root,self.scan,choice,{'posts':[{'at':1180,'thread':None}],'calls':[]},1181,1181,'fixture')
        self.put('state/shop/reservations.json',{'u':{'state':'reserved','sku':'RICE','at':1180}})
        with self.assertRaises(ValueError):proposal(self.root,self.scan,choice,{'posts':[],'calls':[]},1181,1181,'fixture')

    def test_corrupt_hold_state_blocks_new_quotes_and_requests_review(self):
        p=self.put('.local/soft-holds.json',{});p.write_text('broken')
        self.assertTrue(blocked(self.root,'u',now=2000))
        self.assertEqual(lifecycle(self.root,now=2000)['alerts'][0]['state'],'reservation_state_unreadable')
        self.assertEqual(offers(self.root,self.scan,1181,1181),[])

    def test_watcher_notifies_on_stall_then_once_an_hour_without_touching_signed_records(self):
        path=self.put('state/shop/reservations.json',{'u':{'state':'reserved','sku':'RICE','at':1000}})
        before=path.read_bytes();watch=ReservationWatch(self.root)
        d={'observed_at':1000,'reservations':[{'unit_id':'u','status':'reserved_unpaid'}]}
        self.assertFalse(watch.tick(d,1100)[2])
        d['observed_at']=1900;state,changed,notify=watch.tick(d,1900)
        self.assertTrue(notify);self.assertEqual(state['alerts'][0]['state'],'stalled_checkout_unpaid')
        self.assertFalse(state['alerts'][0]['is_sale'])
        self.assertFalse(ReservationWatch(self.root).tick(d,1960)[2],'restart does not repeat alert')
        d['observed_at']=5500;self.assertTrue(watch.tick(d,5500)[2])
        self.assertEqual(before,path.read_bytes())

    def test_actual_accounting_is_required_to_call_a_signed_unit_sold(self):
        setup=test_reservations.ReservationTests();setup.setUp();self.addCleanup(setup.doCleanups)
        verified=setup.result()
        state=lifecycle(setup.root,verified,20000)
        self.assertEqual(state['units'][0]['state'],'checkout_unpaid')
        setup.settle();verified=setup.result()
        self.assertEqual(lifecycle(setup.root,verified,20000)['units'][0]['state'],'sold')
        self.assertEqual(lifecycle(setup.root,None,20000)['units'][0]['state'],'checkout_unverified')

    def test_other_customer_checkout_blocked_before_wallet_and_owner_can_proceed_to_checks(self):
        self.hold();shared=SharedToolbox(self.root,offline_context());box=RoleToolbox(shared,'shop')
        shared.tools={'shop_checkout':{'perm':{'identity':['shop'],'wallet':['sign_jwt']}}}
        other=kit.Event('a2a','another','결제서 주세요',task='other')
        with patch('role_runtime.time.time',return_value=1010),patch.object(shared.safety,'gate',return_value='NEXT EXISTING CHECK'):
            box.customer_request=lambda _:other
            self.assertIn('temporarily held',box.call('shop_checkout',{'unit_id':'u','order_id':other.id})['error'])
            owner=kit.Event('a2a','buyer','결제서 주세요',task='conversation-1');box.customer_request=lambda _:owner
            self.assertEqual(box.call('shop_checkout',{'unit_id':'u','order_id':owner.id})['error'],'NEXT EXISTING CHECK')
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())

    def test_hold_denial_and_administrative_logs_do_not_invent_a_payment_incident(self):
        from strategy.reservations import LOCKED_TEMPORARY
        setup=test_purchased.PurchasedTests();setup.setUp();self.addCleanup(setup.doCleanups)
        setup.append_action('shop_checkout',{'ok':False,'error':LOCKED_TEMPORARY})
        for name in ('operations_reservation_attention','sale_handler_reply','customer_intake_error'):
            setup.append_action(name,{'note':'synthetic administrative event'})
        self.assertIn('purchase_reconciliation',setup.result())
        # A dispatched wallet tool cannot hide behind the same words/log category.
        with (setup.root/'.local/wallet-attempts.jsonl').open('a') as stream:
            stream.write(json.dumps({'id':'unexpected','state':'started','tool':'shop_checkout','request_id':None,'at':20000})+'\n')
        self.assertNotIn('purchase_reconciliation',setup.result())

    def test_real_reply_creates_hold_only_after_freshness_and_preparation_checks(self):
        shared=SharedToolbox(self.root,offline_context());agent=json.loads((ROOT/'agent.json').read_text())
        mind=MultiRoleMind(self.root,agent,None,shared,offline_context(),['shop'],model_factory=FixtureModel)
        shop=mind.minds['shop'];mind.deliver(self.event);self.assertTrue(self.event.intake_done.wait(2))
        with patch('role_runtime.time.time',return_value=1000),patch('role_runtime.read_evidence',return_value=self.data), \
             patch('role_runtime.role_context',return_value=json.dumps(self.context)), \
             patch.object(shared.safety,'status',return_value={'new_trades_allowed':True}):
            shop.reply({'to':self.event.id,'text':'model draft','hold_unit_id':'u'})
        self.assertTrue(self.event.done.is_set());self.assertIn('180초',self.event.answer['reply'])
        self.assertFalse((self.root/'state/shop/reservations.json').exists())
