"""Offline customer deadlines and actual-loop handoff; no network or real JWT."""
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from customer_flow import CustomerFlow
from local_support import ROOT, offline_context
from role_runtime import MultiRoleMind, SharedToolbox, RoleToolbox, PolicyModel, kit
from test_roles import FixtureModel, decision


class CustomerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.event = kit.Event('a2a', 'fixture-buyer', '과자 결제서 주세요')
        self.event.at = 1000
        self.tools = {'shop_evidence': {'perm': {}, 'description': 'fixture reader'},
                      'shop_checkout': {'perm': {'wallet': ['sign_jwt']}, 'description': 'fixture checkout'}}
        self.box = SimpleNamespace(tools=self.tools,reader_ready=lambda:True)
        self.flow = CustomerFlow(self.root)
        self.state = {'stage': 'ready', 'new_trades_allowed': True, 'evidence_issues': []}
        self.context = {'policy': {}, 'calculated_terms': [{'unit_id': 'u', 'sku':'a', 'price_floor':100,
                                                         'observed_grade':'C','warranty_hours':0}]}
        self.messages = [{'role': 'system', 'content': kit.WORLD}, {'role':'user', 'content':'old giant catalog'}]
        self.model = FixtureModel({'llm': {'model': 'fixture'}}, self.root)
        self.addCleanup(patch.stopall)
        patch('customer_flow.time.time', return_value=1001).start()
        self.evidence = patch('customer_flow.read_evidence', return_value={'units':[
            {'id':'u','sku':'a','available':True,'grade':'C','grade_observed_at':1000}]}).start()

    def call(self):
        return json.loads(self.flow.complete(self.model,self.messages,self.box,[self.event],self.context,self.state))

    def test_checkout_then_full_jwt_reply_without_another_model_call(self):
        self.model.outputs=[decision('shop_checkout', order_id=self.event.id,unit_id='u',sku='a',price=150)]
        self.assertEqual(self.call()['action'], 'shop_checkout')
        token = 'synthetic.' + 'x'*5000
        self.box.customer_result={'name':'shop_checkout', 'args':{'order_id':self.event.id},'at':1002,
            'result': {'ok':True,'result':{'status':'ok','checkout_jwt':token,'price':150}}}
        self.state.update(stage='reconcile',new_trades_allowed=False)
        move=self.call()
        self.assertEqual(move['action'],'reply')
        self.assertEqual(move['args']['data']['checkout_jwt'],token)
        self.assertEqual(len(self.model.contexts),1)
        self.assertNotIn('old giant catalog',self.model.contexts[0])

    def test_customer_is_told_which_shop_name_to_pay_under(self):
        # 2026-12-01: four payments were refused as "not signed by this shop's wallet". The checkouts were valid;
        # a customer names the shop in its own buy step and the market checks against that shop's wallet.
        (self.root/'.local').mkdir(exist_ok=True)
        (self.root/'.local/shop-identity.json').write_text(json.dumps({'shop':'살림채움','wallet':'0x1','market':'https://m.invalid'}))
        self.box.customer_result={'name':'shop_checkout','args':{'order_id':self.event.id},'at':1002,
            'result':{'ok':True,'result':{'status':'ok','checkout_jwt':'synthetic.jwt','price':150}}}
        move=self.call()
        self.assertIn("buy의 가게 이름은 '살림채움'",move['args']['text']);self.assertEqual(move['args']['data']['checkout_jwt'],'synthetic.jwt')
        # A refused signature gets the retry instruction at once: no model call, no second checkout.
        self.box.customer_result=None
        for text in ("방금 결제를 시도했는데 '이 결제서는 이 가게 지갑에서 서명한 것이 아니다'라며 결제가 거절됐어요.",
                     '사장님, 보내주신 결제서가 가게 지갑 서명이 맞지 않는다고 결제가 거절됐어요.',
                     '받은 결제서는 가게 지갑 서명이 아니라며 결제가 거절됐어요. 다시 발급해 주세요.'):
            self.event.text=text;calls=len(self.model.contexts);move=self.call()
            self.assertEqual(move['action'],'reply');self.assertIn("'살림채움'",move['args']['text'])
            self.assertIsNone(move['args']['data']);self.assertEqual(len(self.model.contexts),calls)
        # 2026-12-03: when the conversation's checkout is still on record, the same one is attached again.
        self.event.task='conv-1';self.event.text='결제서가 가게 지갑 서명과 일치하지 않아 결제가 거절됐어요.'
        (self.root/'state/shop').mkdir(parents=True,exist_ok=True)
        (self.root/'.local/demand-inbox.json').write_text(json.dumps([{'id':'m-first','conversation':'conv-1'}]))
        record={'state':'reserved','order_id':'m-first','sku':'a','price':150,'grade':'C','claim':'C','warranty_hours':0,'at':900,'checkout_jwt':'synthetic.jwt'}
        (self.root/'state/shop/reservations.json').write_text(json.dumps({'u':record,'other':dict(record,order_id='m-else',checkout_jwt='no')}))
        calls=len(self.model.contexts);move=self.call()
        self.assertEqual(move['args']['data'],{'status':'ok','reused':True,'checkout_jwt':'synthetic.jwt','unit_id':'u','order_id':'m-first',
                                               'sku':'a','price':150,'grade':'C','claim':'C','warranty_hours':0})
        self.assertIn('다시 첨부',move['args']['text']);self.assertEqual(len(self.model.contexts),calls)
        (self.root/'state/shop/reservations.json').write_text(json.dumps({'u':dict(record,at=300)}))
        self.assertIsNone(self.call()['args']['data'],'a checkout older than ten minutes is not sent again')
        log=[json.loads(line) for line in (self.root/'logs/checkout-customers.jsonl').read_text().splitlines()]
        self.assertEqual([(r['what'],r['resent'],r['from']) for r in log[-2:]],[('signature_refused',True,'fixture-buyer'),('signature_refused',False,'fixture-buyer')])
        self.event.task=None
        self.event.text='조건이 괜찮으면 서명된 결제서도 부탁드려요.'
        self.model.outputs=[decision('shop_checkout', order_id=self.event.id,unit_id='u',sku='a',price=150)]
        self.assertEqual(self.call()['action'],'shop_checkout','an ordinary request for a signed checkout is not a complaint')

    def test_background_refresh_does_not_block_customer_or_allow_stale_checkout(self):
        self.state.update(stage='refresh_evidence',new_trades_allowed=False)
        self.model.outputs=[decision('reply',to=self.event.id,text='현재 조건 갱신 중입니다.')]
        self.assertEqual(self.call()['action'],'reply')
        body=json.loads('{'+self.model.contexts[0].split('\n{',1)[1])
        self.assertEqual(body['allowed_actions'],['reply'])
        self.state.update(stage='ready',new_trades_allowed=True)
        self.model.outputs=[decision('shop_checkout',unit_id='u',price=150,order_id=self.event.id)]
        self.assertEqual(self.call()['action'],'shop_checkout')

    def test_near_stale_stock_never_starts_a_full_ledger_scan_in_customer_turn(self):
        self.evidence.return_value={'units':[{'id':'u','sku':'a','available':True,'grade_observed_at':870}]}   # 131 s old; the limit is 120 s since 2026-12-08
        self.model.outputs=[decision('shop_evidence')]
        self.assertEqual(self.call()['action'],'reply')
        body=json.loads('{'+self.model.contexts[0].split('\n{',1)[1])
        self.assertEqual(body['allowed_actions'],['reply'])
        self.assertFalse(body['customer_facts'][0]['current_terms'])

    def test_late_customer_gets_reply_without_a_model_or_trade(self):
        self.event.at=930
        self.assertEqual(self.call()['action'],'reply')
        self.assertEqual(self.model.contexts,[])

    def test_verified_fast_reply_still_works_near_deadline(self):
        self.event.at=935
        with patch('sale_handler.answer',return_value={'reply':'합성 쌀 | RICE | C등급 | 100 크레딧'}):
            move=self.call()
        self.assertIn('RICE',move['args']['text']);self.assertEqual(self.model.contexts,[])

    def test_policy_reads_context_after_inflight_reader_and_releases_lock_for_customer(self):
        shared=SharedToolbox(self.root,offline_context())
        policy=PolicyModel(self.model,self.root,'shop',RoleToolbox(shared,'shop'))
        value={'version':'old'};observed=[];started=threading.Event();context_read=threading.Event();errors=[]
        def context(*args):
            context_read.set();observed.append(value['version']);return json.dumps(value)
        def customer(model,messages,box,events,ctx,state,**kwargs):
            self.assertFalse(shared.execution_lock._is_owned())
            self.assertEqual(ctx['version'],'fresh')
            return decision('reply',to=self.event.id,text='latest observation')
        def worker():
            started.set()
            try:policy.complete(self.messages)
            except BaseException as error:errors.append(error)
        with patch('role_runtime.role_context',side_effect=context), \
             patch.object(shared.safety,'status',return_value=dict(self.state)), \
             patch.object(policy.customer_flow,'complete',side_effect=customer):
            with shared.execution_lock:
                thread=threading.Thread(target=worker);thread.start();self.assertTrue(started.wait(1))
                self.assertFalse(context_read.wait(.05))
                value['version']='fresh'
            thread.join(2)
        self.assertFalse(thread.is_alive());self.assertEqual(errors,[]);self.assertEqual(observed,['fresh'])

    def test_customer_model_has_45_seconds_but_reserves_time_for_tools(self):
        result=decision('reply',to=self.event.id,text='확인 중입니다.')
        with patch.object(self.model,'complete_customer',return_value=result,create=True) as complete:
            self.call()
            self.assertEqual(complete.call_args.kwargs['timeout'],45)   # 2026-12-07: 30 s cut off a fifth of the calls
            self.event.at=960  # 34 seconds remain; reserve 20 for checkout/reply.
            self.call()
            self.assertEqual(complete.call_args.kwargs['timeout'],14)
        self.assertEqual(self.model.contexts,[])

    def test_slow_but_in_budget_customer_reply_is_not_discarded_at_ten_seconds(self):
        def delayed(*args,**kwargs):
            self.assertEqual(kwargs['timeout'],45)
            # A simulated 22-second model response, no real waiting/network.
            patch('customer_flow.time.time',return_value=1023).start()
            return decision('reply',to=self.event.id,text='쌀 재고와 조건을 확인했습니다.')
        with patch.object(self.model,'complete_customer',side_effect=delayed,create=True):
            self.assertIn('쌀 재고',self.call()['args']['text'])

    def test_model_overrunning_customer_deadline_cannot_dispatch_checkout(self):
        def delayed(*args,**kwargs):
            patch('customer_flow.time.time',return_value=1081).start()
            return decision('shop_checkout',order_id=self.event.id,unit_id='u')
        with patch.object(self.model,'complete_customer',side_effect=delayed,create=True):
            move=self.call()
        self.assertEqual(move['action'],'reply');self.assertIsNone(move['args']['data'])

    def test_invalid_grade_timestamp_still_allows_an_honest_customer_reply(self):
        self.evidence.return_value={'units':[{'id':'u','available':True,'grade_observed_at':None}]}
        self.model.outputs=[decision('reply',to=self.event.id,text='현재 등급을 확인해야 합니다.')]
        self.assertEqual(self.call()['action'],'reply')

    def test_no_wholesale_or_repair_in_customer_turn_and_no_invented_jwt(self):
        for action,args in [('shop_purchase',{}),('read_tool',{'name':'shop_evidence'}),
                            ('reply',{'to':self.event.id,'data':{'checkout_jwt':'made-up'}})]:
            self.model.outputs=[decision(action,**args)]
            move=self.call()
            self.assertEqual(move['action'],'reply')
            self.assertIsNone(move['args']['data'])

    def test_failed_checkout_is_not_a_sale_or_a_retry(self):
        self.box.customer_result={'name':'shop_checkout','args':{'order_id':self.event.id},'at':1002,
            'result':{'ok':False,'error':'blocked'}}
        move=self.call()
        self.assertIsNone(move['args']['data'])
        self.assertEqual(self.model.contexts,[])

    def test_observed_grade_replaces_description_before_checkout_dispatch(self):
        self.model.outputs=[decision('shop_checkout',order_id=self.event.id,unit_id='u',sku='a',price=150,
            claim='2026년 햅쌀 씻어나온쌀 5kg 상등급, C등급으로 관찰된 실제 재고')]
        move=self.call()
        self.assertEqual(move['action'],'shop_checkout')
        self.assertEqual(move['args']['claim'],'C')
        from strategy.runtime import checkout_policy_problem
        self.assertIsNone(checkout_policy_problem(move['args'],self.context))

    def test_missing_claim_is_bound_to_verified_grade_without_extra_model_call(self):
        self.model.outputs=[decision('shop_checkout',order_id=self.event.id,unit_id='u',price=150)]
        move=self.call()
        self.assertEqual(move['args']['claim'],'C');self.assertEqual(move['args']['sku'],'a')
        self.assertEqual(len(self.model.contexts),1)

    def test_conflicting_grade_sku_or_unobserved_unit_cannot_dispatch(self):
        for change in ({'claim':'A'},{'claim':'A등급 상품 C등급 관측'},{'claim':'상등급 상품'},
                       {'sku':'other'},{'unit_id':'unknown'}):
            self.flow=CustomerFlow(self.root)
            args=dict(order_id=self.event.id,unit_id='u',sku='a',price=150,claim='C');args.update(change)
            self.model.outputs=[decision('shop_checkout',**args)]
            move=self.call()
            self.assertEqual(move['action'],'reply');self.assertIsNone(move['args']['data'])
        self.evidence.return_value['units'][0]['grade']='B'
        self.model.outputs=[decision('shop_checkout',order_id=self.event.id,unit_id='u',price=150)]
        self.assertEqual(self.call()['action'],'reply')

    def test_reserved_units_are_separate_from_saleable_stock_in_customer_prompt(self):
        self.evidence.return_value={'units':[{'id':'locked','sku':'a','available':False},
            {'id':'free','sku':'b','available':True,'grade_observed_at':1000}],
            'reservations':[{'unit_id':'locked','sku':'a','status':'reserved_unpaid'}]}
        self.model.outputs=[decision('reply',to=self.event.id,text='해당 상품은 예약 중입니다.')]
        self.assertEqual(self.call()['action'],'reply')
        body=json.loads('{'+self.model.contexts[0].split('\n{',1)[1])
        self.assertEqual([u['id'] for u in body['stock']],['free'])
        self.assertEqual(body['reserved_unavailable'][0]['unit_id'],'locked')

    def test_broken_reader_reports_unknown_not_sold_out_and_keeps_reserved_stock_locked(self):
        self.evidence.return_value=None
        self.state['reader_contract']={'passed':False}
        for name,value in {
            '.local/shop-identity.json':{'wallet':'fixture'},
            'state/shop/evidence_raw.json':{'raw':{'inventory':{'round':4,'wallet':'fixture','units':[
                {'unit':'free','sku':'rice'},{'unit':'locked','sku':'snack'}]},
                'catalog':[{'sku':'rice','name':'쌀'},{'sku':'snack','name':'고구마'}]}},
            'state/shop/reservations.json':{'locked':{'state':'reserved'}}}.items():
            path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value))
        move=self.call()
        self.assertIn('쌀 (rice): 이전 조회에서 보유',move['args']['text'])
        self.assertIn('고구마 (snack): 이미 예약됨',move['args']['text'])
        self.assertIn('현재 판매 가능 여부는 확인이 필요',move['args']['text'])
        self.assertEqual(self.model.contexts,[]);self.assertIsNone(move['args']['data'])

    def test_released_rice_is_available_and_known_expiry_reaches_customer_in_one_reply(self):
        self.evidence.return_value={'units':[{'id':'u','sku':'a','available':True,'grade':'C',
            'grade_observed_at':1000,'kind':'food','expires_at':1001+540*3600}],
            'catalog':{'a':{'name':'고구마스틱 500g'}},
            'market_clock':{'local_minus_market_seconds':738},
            'reservations':[{'unit_id':'u','status':'released_unpaid'},
                            {'unit_id':'old','status':'settled'},
                            {'unit_id':'locked','status':'reserved_unpaid'}]}
        self.model.outputs=[decision('reply',to=self.event.id,text='실제 등급과 용량을 확인해 주세요.',offer_unit_ids=['u'])]
        move=self.call();text=move['args']['text']
        for value in ('상품코드 a','현재 등급 C','판매가 100 크레딧','540시간','보증 없음'):
            self.assertIn(value,text)
        self.assertNotIn('offer_unit_ids',move['args'])
        self.assertEqual(len(self.model.contexts),1)
        body=json.loads('{'+self.model.contexts[0].split('\n{',1)[1])
        self.assertEqual([r['unit_id'] for r in body['reserved_unavailable']],['locked'])
        self.assertEqual(body['customer_facts'][0]['remaining_seconds'],540*3600)
        self.assertIsNone(move['args'].get('data'))
        self.assertFalse((self.root/'state/shop/reservations.json').exists())

    def test_reply_cannot_offer_unknown_unit_or_unverified_price(self):
        self.model.outputs=[decision('reply',to=self.event.id,text='',offer_unit_ids=['invented'])]
        self.assertIsNone(self.call()['args']['data'])
        self.evidence.return_value['units'][0]['grade_observed_at']=870
        self.model.outputs=[decision('reply',to=self.event.id,text='',offer_unit_ids=['u'])]
        text=self.call()['args']['text']
        self.assertIn('가격 재확인 중',text);self.assertNotIn('100 크레딧',text)

    def test_fixed_fallback_reply_records_why_without_the_customer_text(self):
        self.model.outputs=['not json']
        move=self.call()
        self.assertIn('결제서를 제공하지 못해',move['args']['text'])
        row=json.loads((self.root/'logs/customer-failures.jsonl').read_text().splitlines()[-1])
        self.assertEqual(row['message'],self.event.id);self.assertEqual(row['error'],'JSONDecodeError')
        self.assertIn('timeout_seconds',row);self.assertNotIn('과자',json.dumps(row,ensure_ascii=False))

    def test_immediate_desk_failure_is_asked_once_more_and_a_slow_one_is_not(self):
        good=decision('reply',to=self.event.id,text='연두부 재고가 있습니다.')
        paused=json.dumps({'thought':'[harness] model desk failure cooldown; no model decision or market action','action':'sleep','args':{'seconds':60,'why':'http_503'}})
        for first in (paused, ValueError('Market model http_503; see logs/model/x.json')):
            self.flow.turns={}
            with patch.object(self.model,'complete_customer',side_effect=[first,good],create=True) as complete, \
                    patch('customer_flow.time.sleep') as pause:
                self.assertIn('연두부 재고',self.call()['args']['text'])
                self.assertEqual(complete.call_count,2);pause.assert_called_once_with(2)
        # Twice in a row: the canned reply, and the cause is recorded.
        self.flow.turns={}
        with patch.object(self.model,'complete_customer',side_effect=[paused,paused],create=True) as complete, patch('customer_flow.time.sleep'):
            self.assertIn('결제서를 제공하지 못해',self.call()['args']['text']);self.assertEqual(complete.call_count,2)
        # A failure that already took its time (a timeout) is not repeated.
        self.flow.turns={}
        def slow(*args,**kwargs):
            patch('customer_flow.time.time',return_value=1046).start()
            return paused
        with patch.object(self.model,'complete_customer',side_effect=slow,create=True) as complete, patch('customer_flow.time.sleep') as pause:
            self.assertIn('결제서를 제공하지 못해',self.call()['args']['text'])
            self.assertEqual(complete.call_count,1);pause.assert_not_called()

    def test_real_kit_loop_runs_gated_checkout_and_replies_to_exact_customer(self):
        agent=json.loads((ROOT/'agent.json').read_text());agent['max_steps']=3
        ctx=offline_context();ctx['addresses']={'shop':'fixture'}
        shared=SharedToolbox(self.root,ctx);shared.tools=self.tools
        mind=MultiRoleMind(self.root,agent,None,shared,ctx,['shop'],model_factory=FixtureModel)
        shop=mind.minds['shop'];mind.deliver(self.event); self.assertTrue(self.event.intake_done.wait(5))
        shop.raw_model.outputs=[decision('shop_checkout',order_id=self.event.id,unit_id='u',sku='a',price=150)]
        with patch.object(shared.safety,'status',return_value=dict(self.state,missing=[],failed_tool=None)), \
             patch.object(shared.safety,'gate',return_value=None) as gate, \
             patch.object(shared.safety,'approval',return_value={'kind':'checkout'}), \
             patch('role_runtime.role_context',return_value=json.dumps(self.context)), \
             patch('role_runtime.checkout_policy_problem',return_value=None) as policy, \
             patch.object(shared,'call',return_value={'ok':True,'result':{'status':'ok','checkout_jwt':'synthetic.jwt'}}) as execute, \
             patch.object(shop,'report_preparation'),patch.object(shop.model,'notify'):
            shop.run_once(shop.fresh())
        self.assertTrue(self.event.done.is_set())
        self.assertEqual(self.event.answer['data']['checkout_jwt'],'synthetic.jwt')
        gate.assert_called_once();policy.assert_called_once();execute.assert_called_once()
