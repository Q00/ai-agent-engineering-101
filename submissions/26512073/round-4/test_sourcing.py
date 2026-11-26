"""Offline missing-SKU follow-up checks; no real purchasing or customer contacts."""
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'course_support'))
import agent_kit as kit
from sourcing_queue import SourcingQueue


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
        self.assertEqual(self.queue.capture(event),[])
        ids=self.queue.capture(event,identified_sku='G87654321')
        self.assertEqual(self.queue.read()['requests'][ids[0]]['messages'][0]['text'],event.text)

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

    def mind(self):
        return kit.Mind(self.root,{},None,types.SimpleNamespace(tools={},listing=lambda:'none'),
                        {'addresses':{'shop':'offline'}},['shop'])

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
