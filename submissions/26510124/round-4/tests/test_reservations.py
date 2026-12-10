"""Synthetic signed reservations, settlement ledger and RPC snapshots; no I/O to market."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import base64
import hashlib
import json
import unittest
from unittest.mock import patch

from local_support import load_kit, offline_context
from role_runtime import SharedToolbox, RoleToolbox
from strategy.reservations import checkout_lock_problem, RESERVATION_ERROR
from strategy.runtime import read_evidence, evidence_diagnostics, role_context
from strategy.checkout_contract import POLICY_PREFIX
import test_purchased as purchased_fixtures


class ReservationTests(unittest.TestCase):
    def test_verified_reservation_placeholder_does_not_lose_full_ledger_timestamp(self):
        from shop_flow import finish_observation
        self.result()
        self.assertTrue(finish_observation(self.root,None,19999.8,20010))
        raw=json.loads((self.root/'state/shop/evidence_raw.json').read_text())
        self.assertEqual(raw['ledger_observed_at'],20000)
        self.assertEqual(json.loads((self.root/'state/shop/evidence.json').read_text())['errors'],[RESERVATION_ERROR])
        # A mismatched balance cannot exploit the same placeholder to pass.
        self.raw['rpc_balance']['result']=hex(97981)
        self.result()
        self.assertFalse(finish_observation(self.root,None,19999.8,20010))
        self.assertNotIn('ledger_observed_at',json.loads((self.root/'state/shop/evidence_raw.json').read_text()))

    write = purchased_fixtures.PurchasedTests.write
    result = purchased_fixtures.PurchasedTests.result
    append_action = purchased_fixtures.PurchasedTests.append_action

    def setUp(self):
        purchased_fixtures.PurchasedTests.setUp(self)
        kit=load_kit(); self.key=kit.maroo.Wallet.generate()
        self.address=self.key.address
        self.write('.local/shop-identity.json',{'wallet':self.address,'market':self.market,'shop':'fixture'})
        self.raw['rpc_wallet']=self.address;self.raw['raw']['inventory']['wallet']=self.address
        for name in ('transaction','receipt'):
            self.raw['rpc_receipts']['0xtx'][name]['result']['from']=self.address
        # One confirmed wholesale payment purchased two units; reserve only u1.
        purchase=self.purchase['request'];purchase['qty']=2
        purchase['quote_response'].update(total=200,goods=200)
        purchase['quote_response']['pay']['wei']='2000'
        second=dict(purchase['result']['units'][0],unit='u2',sku='a')
        purchase['result'].update(total=200,units=[purchase['result']['units'][0],second])
        self.write('state/shop/purchases.json',self.purchase)
        self.raw['rpc_receipts']['0xtx']['transaction']['result']['value']=hex(2000)
        self.raw['raw']['inventory']['units'].append(second)
        self.data['units'].append(dict(self.data['units'][0],id='u2'))
        self.data['money']['balance_wei']=97980;self.raw['rpc_balance']['result']=hex(97980)
        self.raw['raw']['chain'].update(market_fee_bps=100,network_fee_credits=420)
        self.raw['reconciliation']={'ledger_complete':True}
        self.raw['raw']['ledger']=[{'seq':1,'round':4,'ts':19000,'kind':'grant','data':{'shop':'fixture'}}]
        self.payload={'id':'checkout-one','shop':'fixture','shop_url':'https://shop.fixture.invalid',
            'unit':'u1','item':'a','task':'customer-one','price':500,'currency':'credits','iat':19990,
            'claim':'C','warranty_hours':0}
        self.token=kit.mk.jwt_sign(self.key,self.payload)
        self.reservation={'state':'reserved','order_id':'customer-one','sku':'a','price':500,
            'claim':'C','grade':'C','warranty_hours':0,'at':19990,'payload':self.payload,'checkout_jwt':self.token}
        self.write('state/shop/reservations.json',{'u1':self.reservation})
        self.data['errors']=[RESERVATION_ERROR]
        with (self.root/'.local/wallet-attempts.jsonl').open('a') as f:
            f.write(json.dumps({'id':'b','tool':'shop_checkout','request_id':None,'state':'started','at':19990})+'\n')
        with (self.root/'logs/react.jsonl').open('a') as f:
            f.write(json.dumps({'action':'shop_checkout','args':{'unit_id':'u1','order_id':'customer-one'},
                'observation':json.dumps({'ok':True,'result':{'status':'ok','checkout_jwt':self.token,
                                                           'unit_id':'u1'}})})+'\n')

    def settle(self):
        digest=base64.urlsafe_b64encode(hashlib.sha256(self.token.encode()).digest()).rstrip(b'=').decode()
        self.raw['raw']['ledger'].append({'seq':2,'round':4,'ts':19300,'kind':'settle','data':{
            'shop':self.payload['shop_url'],'checkout_hash':digest,'unit':'u1','sku':'a','item':'a',
            'order':'market-order','amount':500,'claim':'C','warranty_hours':0,
            'shop_fee':215,'buyer_fee':215,'market_fee':10,'tx_hash':'0x'+'a'*64,'fee_tx_hash':'0x'+'b'*64}})
        self.raw['raw']['inventory']['units']=self.raw['raw']['inventory']['units'][1:]
        self.data['units']=self.data['units'][1:]
        self.data['money']['balance_wei']+=2850
        self.raw['rpc_balance']['result']=hex(self.data['money']['balance_wei'])

    def test_reserved_unit_is_unavailable_but_other_stock_can_trade_after_restart(self):
        before=(self.root/'state/shop/reservations.json').read_bytes()
        for _ in range(2):
            data=self.result()
            self.assertEqual(data['purchase_reconciliation']['kind'],'reserved-stock-v1')
            self.assertEqual(data['reservations'][0]['status'],'reserved_unpaid')
            self.assertEqual([u['id'] for u in data['units'] if u['available']],['u2'])
            self.assertEqual(evidence_diagnostics(self.root,'shop',20010),[])
            context=json.loads(role_context(self.root,'shop',20010))
            self.assertEqual([t['unit_id'] for t in context['calculated_terms']],['u2'])
            self.assertIsNone(data['forum_due_credits'])
        self.assertEqual((self.root/'state/shop/reservations.json').read_bytes(),before)

    def test_readonly_checkout_replacement_cannot_reclassify_historical_signatures(self):
        folder=self.root/'tools/shop_checkout';folder.mkdir(parents=True,exist_ok=True)
        (folder/'permission.yml').write_text('name: shop_checkout\npermission:\n  identity: [shop]\n')
        self.settle()
        self.assertEqual(self.result()['purchase_reconciliation']['reservation_states']['u1'],'settled')
        # Permission removal is not permission to ignore an unmatched signer call.
        with (self.root/'.local/wallet-attempts.jsonl').open('a') as stream:
            stream.write(json.dumps({'id':'extra','tool':'shop_checkout','state':'started','at':19991})+'\n')
        self.assertNotIn('purchase_reconciliation',self.result())

    def test_completed_sale_needs_matching_ledger_wallet_and_inventory(self):
        self.settle();data=self.result()
        self.assertEqual(data['reservations'][0]['status'],'settled')
        self.assertEqual(data['sales'][0]['receipt_id'],'2')
        self.assertEqual(data['sales'][0]['net_received'],285)
        self.assertGreater(data['sales'][0]['net_profit'],0)
        sale=data['sales'][0]
        self.assertEqual(sale['profit_basis'],'charged_storage')
        self.assertEqual(sale['price']-sale['seller_fee'],sale['net_received'])
        self.assertEqual(sale['net_received']-sale['purchase_cost']-sale['acquisition_overhead_credits'],
                         sale['profit_before_storage_estimate'])
        self.assertEqual(sale['profit_before_storage_estimate'],sale['net_profit'])
        self.assertGreaterEqual(sale['estimated_storage_cost'],0)
        from operations_view import snapshot
        exposed=snapshot(self.root,now=20010)['sales'][0]
        for field in ('profit_basis','price','seller_fee','purchase_cost','acquisition_overhead_credits',
                      'profit_before_storage_estimate','estimated_storage_cost'):
            self.assertEqual(exposed[field],sale[field])
        # The journal walks from the grant to the observed balance: one purchase, then this sale.
        book=snapshot(self.root,now=20010)['journal']
        self.assertEqual([e['kind'] for e in book['events']],['buy','sell'])
        self.assertEqual(book['events'][0]['amount'],-200);self.assertEqual(book['events'][1]['amount'],285)
        self.assertEqual(book['events'][-1]['balance'],book['balance'])
        self.assertEqual(book['capital']-200-book['events'][0]['fees']+285,book['balance'])
        self.assertEqual(book['other_credits'],book['events'][0]['fees'])
        # With more than 200 events the page must still receive the newest ones.
        from operations_view import journal, clean
        import operations_view
        many={str(i):{'status':'confirmed','sku':'a','quote_response':{'total':10},
                      'result':{'units':[{'supplied_at':1000+i,'name':'a'}]}} for i in range(260)}
        with patch.object(operations_view,'read',return_value=many):
            long=clean(journal(self.root,{'purchase_reconciliation':{'ok':True},'launch':{'capital_credits':5000},'sales':[]},5000-2600))
        self.assertEqual(len(long['events']),200)
        self.assertEqual(long['events'][-1]['at'],1259);self.assertEqual(long['events'][-1]['balance'],long['balance'])
        self.assertEqual(evidence_diagnostics(self.root,'shop',20010),[])
        self.assertIsNotNone(checkout_lock_problem(self.root,{'unit_id':'u1','order_id':'another'}))

    def test_real_pre_dispatch_policy_rejection_keeps_other_unit_saleable(self):
        shared=SharedToolbox(self.root,offline_context())
        shared.tools['shop_checkout']={'perm':{'wallet':['sign_jwt']},'description':'synthetic'}
        self.result()
        context=role_context(self.root,'shop',20010)
        args={'unit_id':'u2','sku':'a','order_id':'customer-two','price':500,
              'claim':'C등급으로 관찰된 실제 재고','warranty_hours':0}
        with patch.object(shared.safety,'gate',return_value=None), \
             patch.object(shared.safety,'approval',return_value={'kind':'checkout'}), \
             patch('role_runtime.role_context',return_value=context), \
             patch.object(shared,'call') as execute:
            result=RoleToolbox(shared,'shop').call('shop_checkout',args)
        execute.assert_not_called()
        self.assertEqual(result,{'ok':False,'error':POLICY_PREFIX+'Claim exceeds observed grade'})
        self.append_action('shop_checkout',result)
        data=self.result()
        self.assertEqual([u['id'] for u in data['units'] if u['available']],['u2'])
        self.assertEqual(data['reservations'][0]['status'],'reserved_unpaid')
        self.assertEqual(evidence_diagnostics(self.root,'shop',20010),[])

    def test_incoming_payment_without_settlement_stays_unreconciled(self):
        self.data['money']['balance_wei']+=2850;self.raw['rpc_balance']['result']=hex(self.data['money']['balance_wei'])
        data=self.result()
        self.assertNotIn('purchase_reconciliation',data)
        self.assertFalse(data['units'][0]['available'])
        self.assertEqual(data['reservations'][0]['status'],'reserved_unreconciled')

    def test_listed_duplicate_payment_of_a_verified_sale_is_counted_and_nothing_else(self):
        # 2026-12-09: a customer paid the same 7,686 twice; one settle row; the shop stopped for 13 hours.
        import strategy.purchased as purchased
        self.settle()
        self.data['money']['balance_wei']+=2850;self.raw['rpc_balance']['result']=hex(self.data['money']['balance_wei'])
        self.assertNotIn('purchase_reconciliation',self.result())            # twice the money, one sale: unexplained
        ack={'wallet':self.address.upper().replace('0X','0x'),'credits':285,'duplicate_of':'0x'+'A'*64}
        with patch.dict(purchased.ACKNOWLEDGED_INCOME,{'0x'+'c'*64:ack},clear=True):
            self.assertEqual(self.result()['purchase_reconciliation']['acknowledged_income_credits'],285)
            self.data['money']['balance_wei']+=10;self.raw['rpc_balance']['result']=hex(self.data['money']['balance_wei'])
            self.assertNotIn('purchase_reconciliation',self.result())        # one credit more is still unexplained
            self.data['money']['balance_wei']-=10;self.raw['rpc_balance']['result']=hex(self.data['money']['balance_wei'])
        for wrong in ({'credits':284},{'wallet':'0xother'},{'duplicate_of':'0x'+'d'*64}):
            with patch.dict(purchased.ACKNOWLEDGED_INCOME,{'0x'+'c'*64:dict(ack,**wrong)},clear=True):
                self.assertNotIn('purchase_reconciliation',self.result())    # wrong amount, wallet or original
        with patch.dict(purchased.ACKNOWLEDGED_INCOME,{'0x'+'a'*64:ack},clear=True):
            self.assertNotIn('purchase_reconciliation',self.result())        # the settle transfer itself is no duplicate
        self.data['money']['balance_wei']-=2850;self.raw['rpc_balance']['result']=hex(self.data['money']['balance_wei'])
        with patch.dict(purchased.ACKNOWLEDGED_INCOME,{'0x'+'c'*64:ack},clear=True):
            self.assertNotIn('purchase_reconciliation',self.result())        # listed but the money is not there

    def test_malformed_pending_and_bad_signature_never_unlock(self):
        for change in [{'state':'reserving'},{'checkout_jwt':self.token[:-4]+'xxxx'},{'price':501},{'state':'sold'}]:
            self.write('state/shop/reservations.json',{'u1':dict(self.reservation,**change)})
            data=self.result()
            self.assertNotIn('purchase_reconciliation',data)
            self.assertFalse(data['units'][0]['available'])
        (self.root/'state/shop/reservations.json').write_text('{broken')
        self.assertTrue(all(not u['available'] for u in self.result()['units']))

    def test_missing_ledger_rpc_error_and_partial_payments_remain_blocked(self):
        original=deepcopy(self.raw)
        for mutate in [lambda x:x['reconciliation'].update(ledger_complete=False),
                       lambda x:x['raw']['ledger'][0].update(seq=2),
                       lambda x:x['rpc_nonce_pending'].update(result='0x2'),
                       lambda x:x['rpc_balance'].update(error='unavailable')]:
            self.raw=deepcopy(original);mutate(self.raw)
            self.assertNotIn('purchase_reconciliation',self.result())
        self.raw=original;self.write('state/shop/payments.json',{'order':{'status':'uncertain'}})
        self.assertNotIn('purchase_reconciliation',self.result())

    def test_duplicate_settlement_and_mismatched_fees_fail(self):
        self.settle();original=deepcopy(self.raw)
        for field,value in [('amount',501),('shop_fee',0),('unit','other'),('checkout_hash','wrong'),('sealed','hidden')]:
            self.raw=deepcopy(original);self.raw['raw']['ledger'][-1]['data'][field]=value
            self.assertNotIn('purchase_reconciliation',self.result())
        self.raw=original
        self.raw['raw']['ledger'].append(dict(deepcopy(self.raw['raw']['ledger'][-1]),seq=3))
        self.assertNotIn('purchase_reconciliation',self.result())

    def test_unwarranted_break_of_a_verified_sale_does_not_stop_reconciliation(self):
        # 2026-12-01: a tissue pack sold with warranty 0 broke three hours later. The market records the
        # break and moves no money, yet the old blanket refusal stopped every observation for 2.7 hours.
        self.settle()
        broke={'seq':3,'round':4,'ts':19400,'kind':'broken','data':{'order':'market-order','buyer':'synthetic',
            'shop':self.payload['shop_url'],'unit':'u1','item':'a','hours_after_sale':3.09,
            'warranty_hours':0.0,'refunded':0}}
        self.raw['raw']['ledger'].append(deepcopy(broke))
        data=self.result()
        self.assertEqual(data['purchase_reconciliation']['reservation_states']['u1'],'settled')
        self.assertEqual(data['sales'][0]['receipt_id'],'2')
        original=deepcopy(self.raw)
        # Anything that could be a debt, or that we cannot tie to our own verified sale, still stops.
        for field,value in [('warranty_hours',6),('refunded',500),('unit','other'),('item','other'),
                            ('order','unknown-order'),('sealed','hidden'),('hours_after_sale',None)]:
            self.raw=deepcopy(original);self.raw['raw']['ledger'][-1]['data'][field]=value
            self.assertNotIn('purchase_reconciliation',self.result(),field)

    def test_break_under_a_promised_warranty_still_needs_a_person(self):
        self.payload['warranty_hours']=6
        kit=load_kit();self.token=kit.mk.jwt_sign(self.key,self.payload)
        self.reservation.update(warranty_hours=6,payload=self.payload,checkout_jwt=self.token)
        self.write('state/shop/reservations.json',{'u1':self.reservation})
        log=self.root/'logs/react.jsonl';lines=log.read_text().splitlines()[:-1]
        lines.append(json.dumps({'action':'shop_checkout','args':{'unit_id':'u1','order_id':'customer-one'},
            'observation':json.dumps({'ok':True,'result':{'status':'ok','checkout_jwt':self.token,'unit_id':'u1'}})}))
        log.write_text('\n'.join(lines)+'\n')
        self.settle();self.raw['raw']['ledger'][-1]['data']['warranty_hours']=6
        self.assertEqual(self.result()['purchase_reconciliation']['reservation_states']['u1'],'settled')
        self.raw['raw']['ledger'].append({'seq':3,'round':4,'ts':19400,'kind':'broken','data':{'order':'market-order',
            'shop':self.payload['shop_url'],'unit':'u1','item':'a','hours_after_sale':2.0,'warranty_hours':6.0,'refunded':0}})
        self.assertNotIn('purchase_reconciliation',self.result())

    def test_raw_observation_bound_leaves_room_for_the_growing_ledger(self):
        # 2026-12-01 14:27: evidence_raw.json reached 32,015,605 bytes and every reconciliation stopped.
        from strategy import observations
        self.assertGreaterEqual(observations.RAW_LIMIT,128_000_000)
        self.assertEqual(self.result()['purchase_reconciliation']['kind'],'reserved-stock-v1')
        with patch.object(observations,'RAW_LIMIT',10):
            self.assertNotIn('purchase_reconciliation',self.result())

    def test_strategy_tab_names_what_each_candidate_rests_on(self):
        from operations_view import describe_targets
        inputs=[{'id':'q1','origin':'received_a2a','conversation':'c1'},{'id':'q2','origin':'received_a2a','conversation':'c2'},
                {'id':'q3','origin':'received_a2a','conversation':'c1'},{'id':'forum:7','origin':'forum','conversation':'forum:7'},
                {'id':'town:a','origin':'town','conversation':'town:a'},{'id':'town:b','origin':'town','conversation':'town:b'}]
        products={'tofu':{'name':'두부','kind':'food','list_price':5000},'rice':{'name':'쌀','kind':'food','list_price':20000}}
        self.write('.local/town.json',{'at':19000,'supply':{'rice':{'units':178,'shops':29}}})
        targets=[{'sku':'tofu','scarcity':{'residents':2},'sources':[{'id':'town:a'},{'id':'town:b'}]},
                 {'sku':'rice','sources':[{'id':'q1'},{'id':'q3'},{'id':'q2'},{'id':'forum:7'}]},
                 {'sku':'rice','sources':[{'id':'q1'},{'id':'q3'},{'id':'forum:7'}]},{'sku':'unknown','sources':'broken'}]
        describe_targets(self.root,targets,inputs,products)
        self.assertEqual([t['basis'] for t in targets],['scarce','customers','sales','sales'])
        self.assertEqual(targets[0]['backers'],{'town':2,'forum':0,'customer':0,'market':0});self.assertEqual(targets[0]['other_shops']['shops'],0)
        self.assertEqual(targets[1]['backers'],{'town':0,'forum':1,'customer':2,'market':0},'one customer asking twice is one customer')
        self.assertEqual([s['origin'] for s in targets[1]['sources']],['customer','customer','customer','forum'])
        self.assertEqual(targets[1]['other_shops'],{'units':178,'shops':29,'at':19000});self.assertEqual(targets[3]['name'],'unknown')

    def test_harness_blocks_duplicate_before_tool_or_signer_even_if_reader_says_available(self):
        shared=SharedToolbox(self.root,offline_context())
        shared.tools['shop_checkout']={'perm':{'wallet':['sign_jwt']},'description':'synthetic'}
        with patch.object(shared.safety,'gate',return_value=None) as gate,patch.object(shared,'call') as call:
            for order in ('customer-one','another-customer'):
                out=RoleToolbox(shared,'shop').call('shop_checkout',{'unit_id':'u1','order_id':order})
                self.assertFalse(out['ok'])
            gate.assert_not_called();call.assert_not_called()
        self.assertIsNone(checkout_lock_problem(self.root,{'unit_id':'u2','order_id':'another'}))

    def test_time_passage_never_releases_a_signed_reservation(self):
        self.result()
        data=read_evidence(self.root,'shop',20800)
        self.assertFalse(data['units'][0]['available'])
        self.assertIsNotNone(checkout_lock_problem(self.root,{'unit_id':'u1','order_id':'later'}))

    def test_simultaneous_customers_only_execute_one_checkout_for_free_unit(self):
        shared=SharedToolbox(self.root,offline_context())
        shared.tools['shop_checkout']={'perm':{'wallet':['sign_jwt']},'description':'synthetic'}
        def reserve(name,args):
            self.write('state/shop/reservations.json',{'u1':self.reservation,
                'u2':{'state':'reserving','order_id':args['order_id']}})
            return {'ok':True,'result':{'status':'fixture_only'}}
        with patch.object(shared.safety,'gate',return_value=None), \
             patch.object(shared.safety,'approval',return_value={'kind':'checkout'}), \
             patch('role_runtime.role_context',return_value='{}'), \
             patch('role_runtime.checkout_policy_problem',return_value=None), \
             patch.object(shared,'call',side_effect=reserve) as execute:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(lambda oid:RoleToolbox(shared,'shop').call('shop_checkout',
                    {'unit_id':'u2','order_id':oid}),['one','two']))
        self.assertEqual(sum(r['ok'] is True for r in results),1)
        execute.assert_called_once()
