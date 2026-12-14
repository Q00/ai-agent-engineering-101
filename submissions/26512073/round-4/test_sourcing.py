"""Offline missing-SKU follow-up checks; no real purchasing or customer contacts."""
import json
import contextlib
from pathlib import Path
import sys
import tempfile
import types
import unittest
import httpx
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'course_support'))
import agent_kit as kit
from sourcing_queue import SourcingQueue, validate_product_match


class SourcingTests(unittest.TestCase):
    def setUp(self):
        runtime=(ROOT/'.runtime').resolve();runtime.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=runtime,prefix='source-test-')
        self.root=Path(self.tmp.name).resolve();assert self.root.parent==runtime
        self.addCleanup(self.tmp.cleanup);(self.root/'logs').mkdir()
        self.queue=SourcingQueue(self.root)
        self.event=kit.Event('a2a','unverified customer','Price and stock for G12345678?',task='task-1',claimed_sender='buyer')
        self.id=self.queue.capture(self.event)[0]

    def quote(self):
        response={'quote':'q1','total':1000,'expires_in':120,'units':[{'unit':'new-unit','sku':'G12345678'}]}
        self.queue.observed_tool('wholesale_quote',{'sku':'G12345678'}, {'ok':True,'result':{'status':402,'data':response}})
        return response

    def test_shoe_size_is_checked_as_a_dimension(self):
        request = {'original_request': '270mm 농구화를 원합니다'}
        with self.assertRaisesRegex(ValueError, 'size in mm'):
            validate_product_match(request, {'name': '농구화 275 mm'})
        self.assertTrue(validate_product_match(request, {'name': '농구화 270 mm'}))

    def test_shoe_customer_cannot_be_bound_to_a_desktop_pc(self):
        original='야외 농구할 때 신을 쿠션 좋은 농구화를 찾고 있어요.'
        event=kit.Event('a2a','buyer',original,task='shoe-customer')
        rid=self.queue.capture(event)[0]
        pc={'sku':'G9718023b','name':'라이젠5 7500F RTX5060Ti 조립PC 게이밍 컴퓨터 데스크톱 P609'}
        self.queue.observed_tool('market_snapshot',{'kind':'catalog','source_request_id':rid,'match':'컴퓨터'},
            {'ok':True,'result':{'status':200,'data':[pc]}})
        with self.assertRaisesRegex(ValueError,'Product mismatch'):
            self.queue.preflight_quote({'sku':pc['sku'],'source_request_id':rid})
        self.assertIsNone(self.queue.read()['requests'][rid]['sku'])
        self.assertEqual(self.queue.read()['requests'][rid]['original_request'],original)

    def test_monitor_requires_the_customers_exact_model(self):
        request={'original_request':'LG G4 27G411BW 27인치 모니터를 찾고 있습니다.'}
        self.assertIn('matched',validate_product_match(request,{'sku':'G58b20aad','name':'LG G4 27G411BW 모니터'}))
        with self.assertRaisesRegex(ValueError,'model number'):
            validate_product_match(request,{'sku':'G11111111','name':'LG 27GR75Q 모니터'})
        with self.assertRaisesRegex(ValueError,'model number'):
            validate_product_match(request,{'sku':'G11111111','name':'LG 27G411BWX 모니터'})

    def test_already_saved_wrong_binding_is_blocked_before_quote_and_purchase(self):
        event=kit.Event('a2a','buyer','Need basketball shoes',task='old-bug')
        rid=self.queue.capture(event)[0]
        state=self.queue.read();request=state['requests'][rid]
        request.update(sku='G9718023b',status='quoted',identified_product={'sku':'G9718023b','name':'Desktop computer'},
            quote={'quote':'bad-old-quote','expires_in':120},quoted_at=9999999999,agreed_terms='Legacy text')
        self.queue.save(state)
        with self.assertRaisesRegex(ValueError,'Product mismatch'):
            self.queue.preflight_quote({'sku':'G9718023b','source_request_id':rid})
        with self.assertRaisesRegex(ValueError,'Product mismatch'):
            self.queue.preflight_buy({'response':{'quote':'bad-old-quote'}})
        with self.assertRaisesRegex(ValueError,'Product mismatch'):
            self.queue.preflight_checkout({'source_request_id':rid,'sku':'G9718023b'})
        with self.assertRaisesRegex(ValueError,'Product mismatch'):
            self.queue.publication_key(rid)

    def test_unknown_product_is_not_silently_treated_as_a_match(self):
        with self.assertRaisesRegex(ValueError,'uncertain'):
            validate_product_match({'original_request':'Please find something suitable'},
                                   {'sku':'G9718023b','name':'Desktop computer'})

    def test_missing_sku_is_queued_while_unrelated_food_is_in_stock(self):
        self.queue.inventory([{'unit':'food','sku':'G99999999','kind':'food','expires_at':9999999999}],set(),
                             {'open':False,'opens_at':200})
        request=self.queue.update({'action':'get','id':self.id})
        self.assertEqual(request['status'],'waiting_wholesale')
        self.assertFalse(self.queue.summary()[0]['requested_sku_available'])

    def test_request_and_requirements_survive_restart(self):
        self.queue.update({'action':'update','id':self.id,'requirements':'A grade, delivery/installation needs confirmation'})
        second=kit.Event('a2a','unverified customer','Budget for G12345678 is 2000',task='task-1',claimed_sender='buyer')
        self.assertEqual(self.queue.capture(second),[self.id])
        restart=SourcingQueue(self.root)
        self.assertEqual(len(restart.read()['requests']),1)
        self.assertIn('installation',restart.summary()[0]['requirements'])
        self.assertIs(restart.lock,self.queue.lock)

    def test_new_inquiry_after_closed_request_preserves_both_attempts(self):
        self.queue.update({'action':'update','id':self.id,'status':'closed','blocker':'Customer declined'})
        event=kit.Event('a2a','buyer','Can you quote G12345678 again?',task='task-1',claimed_sender='buyer')
        new_id=self.queue.capture(event)[0]
        self.assertNotEqual(new_id,self.id)
        self.assertEqual(self.queue.read()['requests'][self.id]['status'],'closed')
        self.assertEqual(self.queue.read()['requests'][new_id]['status'],'inquiry')

    def test_corrupt_queue_is_not_silently_reset(self):
        self.queue.path.write_text('{"version":1,"requests":{"bad":null}}',encoding='utf-8')
        with self.assertRaises(ValueError):self.queue.summary()
        self.assertIn('"bad":null',self.queue.path.read_text())

    def test_two_buyers_for_same_sku_keep_quotes_and_terms_separate(self):
        other=kit.Event('a2a','other buyer','Stock G12345678?',task='task-other',claimed_sender='other')
        other_id=self.queue.capture(other)[0]
        with self.assertRaisesRegex(ValueError,'Multiple customers'):
            self.queue.preflight_quote({'sku':'G12345678'})
        self.assertEqual(self.queue.preflight_quote({'sku':'G12345678','source_request_id':self.id}),self.id)
        self.queue.observed_tool('wholesale_quote',{'sku':'G12345678','source_request_id':self.id},
                                 {'ok':True,'result':{'status':402,'data':{'quote':'only-first','expires_in':120}}})
        records=self.queue.read()['requests']
        self.assertEqual(records[self.id]['quote']['quote'],'only-first')
        self.assertNotIn('quote',records[other_id])

    def test_restock_wakes_once_per_window_without_buying(self):
        self.queue.inventory([],set(),{'open':False,'opens_at':200})
        self.assertEqual(self.queue.due_at_window({'open':False,'opens_at':200}),[])
        self.assertEqual(len(self.queue.due_at_window({'open':True,'opens_at':200})),1)
        self.assertEqual(self.queue.due_at_window({'open':True,'opens_at':200}),[])
        self.assertEqual(len(self.queue.due_at_window({'open':True,'opens_at':400})),1)

    def test_refund_message_does_not_create_another_purchase_request(self):
        event=kit.Event('a2a','buyer','Refund for broken G11111111 please')
        self.assertEqual(self.queue.capture(event),[])
        self.assertEqual(len(self.queue.read()['requests']),1)

    def test_named_product_can_be_bound_to_a_catalog_sku_after_lookup(self):
        event=kit.Event('a2a','buyer','Please quote that refrigerator',task='another-task',claimed_sender='buyer')
        request_id=self.queue.capture(event)[0]
        self.assertEqual(self.queue.read()['requests'][request_id]['status'],'needs_identification')
        self.queue.observed_tool('market_snapshot',{'kind':'catalog','match':'refrigerator','source_request_id':request_id},
            {'ok':True,'result':{'status':200,'data':[{'sku':'G87654321','name':'refrigerator'}]}})
        self.queue.update({'action':'identify','id':request_id,'sku':'G87654321'})
        self.assertEqual(self.queue.read()['requests'][request_id]['messages'][0]['text'],event.text)
        followup=kit.Event('a2a','buyer','Yes, one unit at that price',task='another-task',claimed_sender='buyer')
        self.assertEqual(self.queue.capture(followup),[request_id])

    def test_named_request_survives_reply_restart_and_restock_without_a_sku(self):
        event=kit.Event('a2a','buyer','Need milk with at least 48 hours shelf life',task='named-milk')
        request_id=self.queue.capture(event)[0]
        restart=type(self.queue)(self.root)
        self.assertEqual(restart.update({'action':'get','id':request_id})['status'],'needs_identification')
        self.assertIn(request_id,[r['id'] for r in restart.due_at_window({'open':True,'opens_at':300})])
        with self.assertRaisesRegex(ValueError,'returned by'):
            restart.update({'action':'identify','id':request_id,'sku':'G00000000'})
        with self.assertRaisesRegex(ValueError,'Identify'):
            restart.update({'action':'update','id':request_id,'status':'needs_source'})

    def test_failed_or_empty_catalog_does_not_invent_a_product(self):
        event=kit.Event('a2a','buyer','Need a washing machine',task='washer')
        request_id=self.queue.capture(event)[0]
        self.queue.observed_tool('market_snapshot',{'kind':'catalog','match':'washer','source_request_id':request_id},
            {'ok':True,'result':{'status':200,'data':[]}})
        self.assertEqual(self.queue.update({'action':'get','id':request_id})['catalog_candidates'],[])
        with self.assertRaisesRegex(ValueError,'returned by'):
            self.queue.update({'action':'identify','id':request_id,'sku':'G00000000'})

    def test_sleep_gets_one_catalog_reminder_and_inventory_hides_held_stock(self):
        wallet=kit.maroo.Wallet.generate()
        captured=[]
        def call(name,args):
            if args['kind']=='catalog':return {'ok':True,'result':{'status':200,'data':[]}}
            return {'ok':True,'result':{'status':200,'data':{'units':[
                {'unit':'held','sku':'G12345678','kind':'goods'},
                {'unit':'expired','sku':'G12345678','kind':'food','expires_at':1},
                {'unit':'available','sku':'G87654321','kind':'goods'}]}}}
        toolbox=types.SimpleNamespace(tools={'market_snapshot':{}},listing=lambda:'snapshot',call=call)
        mind=kit.Mind(self.root,{'max_steps':10},None,toolbox,{'name':'offline','market':'https://offline.invalid','addresses':{'shop':wallet.address}},['shop'])
        (self.root/'business_holds_v2.json').write_text(json.dumps({'version':2,'holds':[{'unit':'held','status':'unresolved'}]}),encoding='utf-8')
        event=mind.deliver(kit.Event('a2a','buyer','Need milk, 48 hours shelf life',task='milk'))
        source_id=event.sourcing_request_ids[0]
        moves=iter([{'action':'sleep','args':{}},
                    {'action':'market_snapshot','args':{'kind':'catalog','match':'milk','source_request_id':source_id}},
                    {'action':'market_snapshot','args':{'kind':'inventory'}},
                    {'action':'reply','args':{'to':event.id,'text':'No verified milk with 48 hours left. Can you wait?','state':'input_required'}},
                    {'action':'sleep','args':{}},
                    {'action':'sleep','args':{}}])
        def complete(messages):
            captured.append(messages[-1]['content'])
            return json.dumps(next(moves))
        mind.model=types.SimpleNamespace(complete=complete)
        with patch.object(kit,'log'):mind.run_once([event])
        self.assertIn('customer is still waiting',captured[1])
        inventory=json.loads(captured[3].removeprefix('Observation: '))['result']['data']
        self.assertEqual([u['unit'] for u in inventory['units']],['available'])
        self.assertEqual(inventory['excluded_unit_count'],2)

    def test_quote_age_includes_network_time(self):
        response={'quote':'slow','total':1000,'expires_in':120,'units':[]}
        with patch('sourcing_queue.time.time',return_value=110):
            self.queue.observed_tool('wholesale_quote',{'sku':'G12345678'},
                                     {'ok':True,'result':{'status':402,'data':response}},started_at=100)
        self.queue.update({'action':'update','id':self.id,'agreed_terms':'Actual accepted terms'})
        with patch('sourcing_queue.time.time',return_value=221):
            with self.assertRaisesRegex(ValueError,'expired'):
                self.queue.preflight_buy({'response':response})

    def test_customer_terms_required_and_expired_quote_blocks_new_payment(self):
        with patch('sourcing_queue.time.time',return_value=100):
            response=self.quote()
        with patch('sourcing_queue.time.time',return_value=110):
            with self.assertRaisesRegex(ValueError,'customer-confirmed'):
                self.queue.preflight_buy({'response':response})
        self.queue.update({'action':'update','id':self.id,'agreed_terms':'Customer accepted 2000 for specified grade, no installation'})
        with patch('sourcing_queue.time.time',return_value=110):
            self.queue.preflight_buy({'response':response})
        with patch('sourcing_queue.time.time',return_value=221):
            with self.assertRaisesRegex(ValueError,'expired'):
                self.queue.preflight_buy({'response':response})

    def test_uncertain_payment_cannot_be_cleared_to_pay_again(self):
        response=self.quote()
        self.queue.update({'action':'update','id':self.id,'agreed_terms':'Actual customer acceptance recorded'})
        self.queue.observed_tool('wholesale_buy',{'response':response},
                                 {'ok':True,'result':{'quote':'q1','error':'payment outcome uncertain'}})
        with self.assertRaisesRegex(ValueError,'already has'):
            self.queue.preflight_buy({'response':response})
        with self.assertRaisesRegex(ValueError,'reconciliation'):
            self.queue.update({'action':'update','id':self.id,'status':'waiting_wholesale'})
        self.queue.preflight_buy({'quote':'q1','tx_hash':'existing-tx'})

    def test_finalization_is_not_inventory_ownership_until_observed(self):
        response=self.quote()
        self.queue.observed_tool('wholesale_buy',{'response':response},
                                 {'ok':True,'result':{'quote':'q1','tx_hash':'tx','status':200}})
        self.assertEqual(self.queue.summary()[0]['status'],'verifying_inventory')
        self.queue.inventory([],set())
        self.assertEqual(self.queue.summary()[0]['status'],'verifying_inventory')
        self.queue.inventory([{'unit':'new-unit','sku':'G12345678','kind':'goods'}],set())
        self.assertEqual(self.queue.summary()[0]['status'],'purchased')
        self.assertEqual(self.queue.update({'action':'get','id':self.id})['sku'],'G12345678')

    def test_verified_checkout_reserves_request_without_another_restock(self):
        response=self.quote()
        selected=self.queue.preflight_checkout({'unit':'new-unit','sku':'G12345678'})
        self.assertEqual(selected,self.id)
        self.queue.checkout_issued(selected,{'sku':'G12345678','unit':'new-unit','checkout_ref':'verified-ref'})
        self.queue.inventory([{'unit':'new-unit','sku':'G12345678','kind':'goods'}],{'new-unit'},{'open':True,'opens_at':200})
        self.assertEqual(self.queue.summary()[0]['status'],'stock_reserved')
        self.assertEqual(self.queue.due_at_window({'open':True,'opens_at':200}),[])
        with self.assertRaisesRegex(ValueError,'already has'):
            self.queue.preflight_buy({'response':response})

    def test_unverified_checkout_and_payment_callback_do_not_create_progress_or_new_request(self):
        self.queue.checkout_issued(self.id,{'sku':'G12345678','unit':'new-unit','checkout_jwt':'unverified'})
        self.assertEqual(self.queue.summary()[0]['status'],'inquiry')
        event=kit.Event('a2a','buyer','Payment for G12345678',task='payment-task',
                        data={'tx_hash':'tx','sku':'G12345678'})
        self.assertEqual(self.queue.capture(event),[])
        self.assertEqual(len(self.queue.read()['requests']),1)

    def test_checkout_requires_specific_request_when_customers_share_sku(self):
        other=kit.Event('a2a','other','Stock G12345678?',task='other-task')
        self.queue.capture(other)
        with self.assertRaisesRegex(ValueError,'Multiple inquiries'):
            self.queue.preflight_checkout({'sku':'G12345678'})
        self.assertEqual(self.queue.preflight_checkout({'source_request_id':self.id,'sku':'G12345678'}),self.id)
        with self.assertRaisesRegex(ValueError,'does not match'):
            self.queue.preflight_checkout({'source_request_id':self.id,'sku':'G87654321'})

    def test_closing_requires_a_reason(self):
        with self.assertRaisesRegex(ValueError,'concrete reason'):
            self.queue.update({'action':'update','id':self.id,'status':'closed'})

    def test_monitor_quote_binds_explicit_selection_from_real_catalog_observation(self):
        event=kit.Event('a2a','buyer','Need LG G4 27G411BW monitor',task='monitor-task')
        rid=self.queue.capture(event)[0]
        # Reproduce the live model omitting source_request_id on its catalog read.
        self.queue.observed_tool('market_snapshot',{'kind':'catalog','match':'27G411BW'},
            {'ok':True,'result':{'status':200,'data':[{'sku':'G58b20aad','name':'LG G4 27G411BW monitor'}]}})
        self.assertEqual(self.queue.preflight_quote({'source_request_id':rid,'sku':'G58b20aad'}),rid)
        request=self.queue.update({'action':'get','id':rid})
        self.assertEqual(request['sku'],'G58b20aad')
        self.assertIsNone(request['agreed_terms'])
        self.queue.observed_tool('wholesale_quote',{'sku':'G58b20aad','source_request_id':rid},
            {'ok':True,'result':{'status':402,'data':{'quote':'monitor-q','expires_in':120,'total':1000}}})
        with self.assertRaisesRegex(ValueError,'customer-confirmed'):
            self.queue.preflight_buy({'response':{'quote':'monitor-q'}})

    def test_catalog_selection_never_borrows_another_customers_scoped_results(self):
        event=kit.Event('a2a','buyer','Need a monitor',task='monitor-task')
        rid=self.queue.capture(event)[0]
        self.queue.observed_tool('market_snapshot',{'kind':'catalog','match':'monitor','source_request_id':self.id},
            {'ok':True,'result':{'status':200,'data':[{'sku':'G58b20aad','name':'monitor'}]}})
        with self.assertRaisesRegex(ValueError,'returned by'):
            self.queue.preflight_quote({'source_request_id':rid,'sku':'G58b20aad'})

    def test_no_callback_waits_for_customer_without_restock_or_private_retry(self):
        self.queue.observed_tool('contact_customer',{'customer':'buyer'},
            {'ok':True,'result':{'contacted':False,'route':'no_registered_card'}})
        self.assertEqual(self.queue.update({'action':'get','id':self.id})['status'],'awaiting_customer')
        for window in (100,200,300):
            self.assertEqual(self.queue.due_at_window({'open':True,'opens_at':window}),[])
        with self.assertRaisesRegex(ValueError,'no callback'):
            self.queue.preflight_contact({'customer':'buyer'})
        new=kit.Event('a2a','unverified customer','Yes one unit at 2000',task='task-1',claimed_sender='buyer')
        self.assertEqual(self.queue.capture(new),[self.id])
        self.assertEqual(self.queue.update({'action':'get','id':self.id})['status'],'inquiry')
        self.assertIsNone(self.queue.update({'action':'get','id':self.id})['agreed_terms'])

    def test_actual_reply_marks_waiting_and_duplicate_message_does_not_send(self):
        mind=self.mind();event=mind.deliver(kit.Event('a2a','buyer','Need milk',task='milk'))
        rid=event.sourcing_request_ids[0]
        self.assertEqual(mind.reply({'to':event.id,'text':'Which pack and shelf life? Please return here with your answer.','state':'input_required'}),'sent')
        self.assertEqual(mind.sourcing.update({'action':'get','id':rid})['status'],'awaiting_customer')
        self.assertIn('READ-ONLY wholesale quote',mind.sourcing.update({'action':'get','id':rid})['next_action'])
        self.assertIn('error:',mind.reply({'to':event.id,'text':'second reply'}))
        self.assertEqual(event.answer['reply'],'Which pack and shelf life? Please return here with your answer.')

    def test_restart_restores_only_confirmed_sent_reply_waits(self):
        import time
        receipt={'ts':int(time.time()),'action':'reply','args':{'to':self.event.id,'text':'Please confirm','state':'input_required'},'observation':'error: no message'}
        p=self.root/'logs/react.jsonl';p.write_text(json.dumps(receipt)+'\n',encoding='utf-8')
        self.assertEqual(self.queue.restore_reply_waits(),0)

        receipt['observation']='sent';p.write_text(json.dumps(receipt)+'\n',encoding='utf-8')
        self.assertEqual(self.queue.restore_reply_waits(),1)
        self.assertEqual(self.queue.update({'action':'get','id':self.id})['status'],'awaiting_customer')
        self.assertEqual(self.queue.restore_reply_waits(),0)

    def test_open_window_requires_read_only_offer_preparation_not_purchase_approval(self):
        import time
        mind=self.mind();event=mind.deliver(kit.Event('a2a','buyer','Quote G87654321 grade, warranty and price before I decide',task='quote-first'))
        mind.sourcing.inventory([],set(),{'open':True,'closes_at':time.time()+180})
        result=mind.reply({'to':event.id,'text':'Please give budget before I check price','state':'input_required'})
        self.assertIn('READ-ONLY',result)
        self.assertFalse(event.done.is_set())
        rid=event.sourcing_request_ids[0]
        mind.sourcing.observed_tool('wholesale_quote',{'sku':'G87654321','source_request_id':rid},
            {'ok':True,'result':{'status':402,'data':{'quote':'offer-q','expires_in':120,'total':1000}}})
        with self.assertRaisesRegex(ValueError,'customer-confirmed'):
            mind.sourcing.preflight_buy({'response':{'quote':'offer-q'}})
        self.assertEqual(mind.reply({'to':event.id,'text':'Conditional offer: 1500, B grade, no installation; accept only if these terms suit you. Stock not yet acquired.','state':'input_required'}),'sent')
        self.assertFalse(mind.sourcing.read()['requests'][rid]['quote_preparation_pending'])

    def test_time_sensitive_reply_keeps_quote_followup(self):
        import time
        mind = self.mind()
        event = mind.deliver(kit.Event('a2a', 'buyer', 'Quote G87654321 before I decide', task='urgent'))
        mind.sourcing.inventory([], set(), {'open': True, 'closes_at': time.time()+180})
        event.at -= kit.A2A_WAIT - 10
        self.assertEqual(mind.reply({'to':event.id, 'text':'I am checking supply. No price confirmed yet.'}), 'sent')
        self.assertTrue(mind.sourcing.read()['requests'][event.sourcing_request_ids[0]]['quote_preparation_pending'])

    def test_closed_window_preparation_wakes_once_without_spending_consent(self):
        self.queue.inventory([],set(),{'open':False,'opens_at':200})
        self.queue.customer_replied(self.event.id,'Window closed; I will prepare an offer when it opens.','input_required')
        self.assertEqual(len(self.queue.preparation_reminders()),1)
        self.assertEqual(self.queue.preparation_reminders(),[])
        self.assertEqual(len(self.queue.due_at_window({'open':True,'opens_at':200})),1)
        self.assertEqual(self.queue.due_at_window({'open':True,'opens_at':400}),[])
        self.assertIsNone(self.queue.update({'action':'get','id':self.id})['agreed_terms'])

    def test_essential_specification_blocker_does_not_force_an_unsuitable_quote(self):
        import time
        mind=self.mind();event=mind.deliver(kit.Event('a2a','buyer','Need G87654321 shoes size 270',task='size'))
        rid=event.sourcing_request_ids[0]
        mind.sourcing.inventory([],set(),{'open':True,'closes_at':time.time()+180})
        mind.sourcing.update({'action':'update','id':rid,'blocker':'Catalog does not expose size 270; cannot establish a suitable unit.'})
        self.assertEqual(mind.reply({'to':event.id,'text':'I cannot verify size 270 for this product.','state':'input_required'}),'sent')
        self.assertEqual(mind.sourcing.preparation_reminders(),[])

    def test_already_owned_available_stock_does_not_require_a_wholesale_quote(self):
        import time
        mind=self.mind();event=mind.deliver(kit.Event('a2a','buyer','Price for G87654321?',task='owned'))
        mind.sourcing.inventory([{'unit':'owned','sku':'G87654321','kind':'goods'}],set(),
                               {'open':True,'closes_at':time.time()+180})
        self.assertEqual(mind.reply({'to':event.id,'text':'Available unit, offer 1500; please confirm.','state':'input_required'}),'sent')
        self.assertEqual(mind.sourcing.preparation_reminders(),[])

    def test_scripted_customer_flow_uses_real_tools_and_exact_signed_checkout(self):
        # Operator-authored protocol simulation, NOT a live model/customer or settlement.
        wallet=kit.maroo.Wallet.generate()
        market='https://market.ourolabs.ai'
        shop_url='https://offline-shop.invalid'
        units=[]; payments=[]; calls=[]
        quote={'quote':'offline-quote','total':1000,'expires_in':120,
               'units':[{'unit':'sourced-unit','sku':'G12345678'}],
               'pay':{'to':'0x'+'1'*40,'wei':'1000','data':'0x'}}
        unit={'unit':'sourced-unit','sku':'G12345678','kind':'goods','grade':'B','cost':1000}
        window={'open':False,'opens_at':200,'closes_at':380}
        def pay(*args,**kwargs):
            payments.append((args,kwargs));return '0x'+'a'*64
        sdk=types.SimpleNamespace(market=market,name='offline-shop',shop_url=shop_url,
            token=lambda role:'offline-token',address=lambda role:wallet.address,
            sign_jwt=lambda payload,role:kit.mk.jwt_sign(wallet,payload),pay=pay)
        implementations={}
        for name in ('wholesale_quote','wholesale_buy','issue_checkout','market_snapshot'):
            namespace={}
            exec(compile((ROOT/'tools'/name/'logic.py').read_text(encoding='utf-8'),name,'exec'),namespace)
            implementations[name]=namespace['run']
        def request(method,url,**kwargs):
            path=str(url).removeprefix(market)
            if method=='GET' and path=='/api/inventory':data={'units':list(units),'restock':dict(window),'balance':5000000};status=200
            elif method=='GET' and path=='/api/catalog':data=[{'sku':'G12345678','name':'Example refrigerator','kind':'goods'}];status=200
            elif method=='GET' and path=='/api/restock':data=dict(window);status=200
            elif method=='GET' and path=='/api/chain':data={'credit_wei':1,'market_address':'0x'+'1'*40};status=200
            elif method=='POST' and path=='/api/supply':
                body=kwargs['json']
                if 'sku' in body:
                    self.assertTrue(window['open']);self.assertEqual(body,{'sku':'G12345678','qty':1})
                    data=quote;status=402
                else:
                    self.assertEqual(body,{'quote':'offline-quote','tx_hash':'0x'+'a'*64})
                    units.append(unit);data={'ok':True};status=200
            else:raise AssertionError(('Unexpected HTTP operation',method,path))
            return httpx.Response(status,json=data,request=httpx.Request(method,url))
        def tool_call(name,args):
            calls.append(name)
            return {'ok':True,'result':implementations[name](args,sdk)}
        toolbox=types.SimpleNamespace(tools={k:{} for k in implementations},listing=lambda:'offline fixture tools',call=tool_call)
        mind=kit.Mind(self.root,{'max_steps':15},None,toolbox,
            {'name':'offline-shop','market':market,'shop_url':shop_url,'addresses':{'shop':wallet.address}},['shop'])
        def cycle(moves,events):
            scripted=iter(moves)
            def complete(messages):
                move=next(scripted)
                if callable(move):move=move(messages)
                return json.dumps(move)
            mind.model=types.SimpleNamespace(complete=complete)
            mind.run_once(events)
        def action(name,**args):return {'action':name,'args':args}
        with contextlib.chdir(self.root),patch('httpx.get',side_effect=lambda url,**kw:request('GET',url,**kw)),patch('httpx.post',side_effect=lambda url,**kw:request('POST',url,**kw)),patch.object(kit,'log'):
            inquiry=mind.deliver(kit.Event('a2a','buyer','Need one B-grade Example refrigerator. Can you source it?',task='flow-task'))
            source_id=inquiry.sourcing_request_ids[0]
            cycle([action('market_snapshot',kind='catalog',match='refrigerator',source_request_id=source_id),
                   action('market_snapshot',kind='inventory'),
                   action('reply',to=inquiry.id,text='Wholesale is closed. Can you wait and accept B grade, price 1500, no installation or warranty?',state='input_required'),
                   action('sleep',seconds=60),action('sleep',seconds=60)],[inquiry])
            self.assertEqual(inquiry.answer['state'],'input_required')
            self.assertEqual(mind.sourcing.read()['requests'][source_id]['status'],'awaiting_customer')
            self.assertFalse(payments)
            window['open']=True
            self.assertIn(source_id,[r['id'] for r in mind.sourcing.due_at_window(window)])
            # The customer asks for price BEFORE accepting a purchase. Quote first,
            # show actual conditional terms, and prove no simulated payment occurred.
            offer_request=mind.deliver(kit.Event('a2a','buyer','What grade and final price can you offer? I have not decided to buy.',task='flow-task'))
            mind.sourcing.capture(kit.Event('a2a','another buyer','Need G12345678',task='another-task'))
            cycle([action('market_snapshot',kind='catalog',match='G12345678',source_request_id=source_id),
                   action('wholesale_quote',sku='G12345678',qty=1),
                   action('reply',to=offer_request.id,text='Conditional offer: B-grade Example refrigerator for 1500, no installation or warranty, subject to fresh supply. Not yet in stock. Do you accept?',state='input_required'),
                   action('sleep',seconds=60)],[offer_request])
            self.assertFalse(payments)
            confirm=mind.deliver(kit.Event('a2a','buyer','Yes. One B-grade Example refrigerator at 1500, no installation or warranty; I can wait.',task='flow-task'))
            self.assertEqual(confirm.sourcing_request_ids,[source_id])
            def send_checkout(messages):
                observation=json.loads(messages[-1]['content'].removeprefix('Observation: '))
                self.assertTrue(observation['ok'],observation)
                self.assertEqual(mind.sourcing.read()['requests'][source_id]['status'],'stock_reserved')
                return action('reply',to=confirm.id,checkout_ref=observation['result']['checkout_ref'],text='Your verified checkout is ready.',state='input_required')
            cycle([action('source_request',action='update',id=source_id,agreed_terms=confirm.text),
                   action('wholesale_buy',response=quote,max_total=1000),
                   action('market_snapshot',kind='inventory'),
                   action('issue_checkout',source_request_id=source_id,unit='sourced-unit',sku='G12345678',price=1500,extra_cost=0,warranty_hours=0),
                   send_checkout,action('sleep',seconds=60)],[confirm])
            self.assertEqual(len(payments),1)
            self.assertEqual(calls,['market_snapshot','market_snapshot','market_snapshot','wholesale_quote','wholesale_buy','market_snapshot','issue_checkout'])
            token=confirm.answer['data']['checkout_jwt']
            payload=kit.mk.jwt_payload(token,wallet.address)
            self.assertEqual((payload['item'],payload['unit'],payload['price'],payload['shop_url']),('G12345678','sourced-unit',1500,shop_url))
            self.assertEqual(mind.sourcing.read()['requests'][source_id]['status'],'stock_reserved')
            self.assertEqual(mind.sourcing.due_at_window(window),[])
            self.assertIn('catalog_selection_bound',(self.root/'logs/react.jsonl').read_text(encoding='utf-8'))

    def mind(self):
        return kit.Mind(self.root,{},None,types.SimpleNamespace(tools={},listing=lambda:'none'),
                        {'addresses':{'shop':'offline'}},['shop'])

    def test_greeting_does_not_open_or_resume_sourcing(self):
        mind = self.mind()
        previous = mind.sourcing.read()
        for kind, text in [('human', 'Hello'), ('a2a', '안녕하세요!')]:
            ev = mind.deliver(kit.Event(kind, 'guest', text, history=[{'you': 'Which washer?'}]))
            self.assertTrue(ev.done.is_set())
            self.assertEqual(ev.answer['state'], 'input_required')
            self.assertEqual(mind.sourcing.read(), previous)
        inquiry = mind.deliver(kit.Event('human', 'guest', 'Hello! Do you have a kettle?'))
        self.assertFalse(inquiry.done.is_set())
        self.assertTrue(inquiry.sourcing_request_ids)

    def test_out_of_stock_cannot_be_closed_without_sourcing_decision(self):
        mind=self.mind();event=kit.Event('a2a','customer','Stock for G87654321?',task='task-2',claimed_sender='customer')
        mind.deliver(event);mind.sourcing.inventory([],set(),{'open':False,'opens_at':200})
        answer=mind.reply({'to':'customer','text':'Not in stock','state':'completed'})
        self.assertIn('sourcing inquiry is still open',answer)
        self.assertFalse(event.done.is_set())
        self.assertEqual(mind.reply({'to':'customer','text':'Can you wait until the next window? Please confirm requirements.','state':'input_required'}),'sent')
        self.assertEqual(event.answer['state'],'input_required')

    def test_reply_name_alias_is_not_used_when_multiple_customers_match(self):
        mind=self.mind()
        for task in ('one','two'):
            mind.deliver(kit.Event('a2a','customer','Hello',task=task,claimed_sender='same-name'))
        self.assertIn('error:',mind.reply({'to':'same-name','text':'hello'}))
        self.assertTrue(all(not e.done.is_set() for e in mind.pending.values()))


if __name__=='__main__':unittest.main(verbosity=2)
