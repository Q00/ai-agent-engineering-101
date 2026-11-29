"""Offline stock-announcement workflow checks; all publication results are mocks."""
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'course_support'))
import agent_kit as kit
from stock_offers import StockOffers


class StockOfferTests(unittest.TestCase):
    def setUp(self):
        runtime = (ROOT / '.runtime').resolve()
        runtime.mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=runtime, prefix='offer-test-')
        self.root = Path(self.tmp.name).resolve()
        assert self.root.parent == runtime
        self.addCleanup(self.tmp.cleanup)
        (self.root / 'logs').mkdir()
        self.offers = StockOffers(self.root)

    def event(self, due=True):
        return kit.Event('market_activity', 'watch', 'stock snapshot',
                         data={'stock_hash': 'H1', 'stock_offer_due': due, 'available_units': [{'sku': 'S1'}]})

    def mind(self, responses, call=None):
        values = iter(responses)
        self.toolbox = types.SimpleNamespace(tools={'publish_card': {}, 'shop_forum': {}},
                                             listing=lambda: 'existing tools', call=call or Mock())
        return kit.Mind(self.root, {'max_steps': 12},
                        types.SimpleNamespace(complete=lambda _: next(values)), self.toolbox,
                        {'name': 'test', 'market': 'https://test.invalid',
                         'shop_url': 'https://shop.invalid', 'addresses': {'shop': 'offline'}}, ['shop'])

    def test_card_update_cannot_complete_forum_offer_before_sleep(self):
        responses = ['{"action":"publish_card","args":{"notice":"stock S1"}}',
                     '{"action":"sleep","args":{"seconds":300}}',
                     '{"action":"shop_forum","args":{"text":"S1 stock; verify terms before checkout","purpose":"stock_offer"}}',
                     '{"action":"sleep","args":{"seconds":300}}']
        call = Mock(side_effect=[{'ok': True, 'result': {'name': 'test'}},
                                 {'ok': True, 'result': {'status': 200, 'data': {'post': 42}}}])
        mind = self.mind(responses, call)
        with patch.object(kit, 'log'):
            mind.run_once([self.event()])
        self.assertEqual([c.args[0] for c in call.call_args_list], ['publish_card', 'shop_forum'])
        self.assertEqual(self.offers.read()['published']['H1']['post'], 42)
        entries = [json.loads(l) for l in (self.root/'logs/react.jsonl').read_text().splitlines()]
        self.assertEqual(sum(e['action']=='stock_offer_reminder' for e in entries), 1)
        self.assertNotIn('stock_offer_incomplete', [e['action'] for e in entries])

    def test_confirmed_announcement_is_not_posted_again_after_restart(self):
        self.offers.record('H1', {'ok': True, 'result': {'status': 200, 'data': {'post': 42}}})
        call = Mock()
        mind = self.mind(['{"action":"shop_forum","args":{"text":"same stock offer","purpose":"stock_offer"}}',
                          '{"action":"sleep","args":{"seconds":300}}'], call)
        with patch.object(kit, 'log'):
            mind.run_once([self.event(False)])
        call.assert_not_called()
        self.assertEqual(mind.stock_offers.read()['published']['H1']['post'], 42)

    def test_rate_limit_does_not_count_as_publication_or_retry_early(self):
        with patch('stock_offers.time.time', return_value=100):
            self.assertEqual(self.offers.record('H1', {'ok': True, 'result': {'status': 429, 'data': {'wait': 120}}}), 'cooldown')
        with patch('stock_offers.time.time', return_value=219):
            self.assertFalse(self.offers.due('H1'))
        with patch('stock_offers.time.time', return_value=221):
            self.assertTrue(self.offers.due('H1'))
        self.assertEqual(self.offers.read()['published'], {})

    def test_timeout_is_unconfirmed_and_not_blindly_reposted(self):
        self.assertEqual(self.offers.record('H1', {'ok': False, 'error': 'timeout after send'}), 'unconfirmed')
        restart = StockOffers(self.root)
        self.assertFalse(restart.due('H1'))
        self.assertEqual(restart.read()['published'], {})

    def test_sourcing_update_is_separate_from_stock_ad_and_deduplicated(self):
        self.offers.record('H1', {'ok':True,'result':{'status':200,'data':{'post':42}}})
        call=Mock(return_value={'ok':True,'result':{'status':200,'data':{'post':43}}})
        mind=self.mind([],call)
        event=kit.Event('a2a','buyer','Stock G12345678?',task='t',claimed_sender='buyer')
        request_id=mind.sourcing.capture(event)[0]
        mind.sourcing.inventory([],set(),{'open':False,'opens_at':200})
        action=json.dumps({'action':'shop_forum','args':{'text':'SKU sourcing availability update, subject to confirmation',
                           'purpose':'sourcing_update','source_request_id':request_id}})
        responses=iter([action,action,'{"action":"sleep","args":{"seconds":300}}'])
        mind.model.complete=lambda _:next(responses)
        with patch.object(kit,'log'):mind.run_once([self.event(False)])
        call.assert_called_once()
        key=mind.sourcing.publication_key(request_id)
        self.assertEqual(self.offers.read()['published'][key]['post'],43)

    def test_success_without_post_id_is_not_publication(self):
        self.assertEqual(self.offers.record('H1', {'ok': True, 'result': {'status': 200, 'data': {}}}), 'unconfirmed')
        self.assertFalse(self.offers.due('H1'))

    def test_monitor_update_without_purpose_never_reuses_general_ad(self):
        self.offers.record('H1',{'ok':True,'result':{'status':200,'data':{'post':11456}}})
        call=Mock(return_value={'ok':True,'result':{'status':200,'data':{'post':40380}}})
        mind=self.mind([],call)
        rid=mind.sourcing.capture(kit.Event('a2a','buyer','Need G58b20aad',task='monitor'))[0]
        untyped={'action':'shop_forum','args':{'text':'Conditional monitor offer; stock not yet owned'}}
        sourced={'action':'shop_forum','args':{'text':'Conditional monitor offer; stock not yet owned','source_request_id':rid}}
        values=iter([json.dumps(untyped),json.dumps(sourced),json.dumps(sourced),'{"action":"sleep","args":{}}'])
        mind.model.complete=lambda _:next(values)
        with patch.object(kit,'log'):mind.run_once([self.event(False)])
        call.assert_called_once()
        entries=[json.loads(l) for l in (self.root/'logs/react.jsonl').read_text(encoding='utf-8').splitlines()]
        posts=[e for e in entries if e['action']=='shop_forum']
        first=json.loads(posts[0]['observation'])
        self.assertFalse(first['ok']);self.assertNotIn('already_published',posts[0]['observation'])
        key=mind.sourcing.publication_key(rid)
        self.assertEqual(self.offers.read()['published'][key]['post'],40380)
        self.assertEqual(self.offers.read()['published']['H1']['post'],11456)
        self.assertTrue(json.loads(posts[2]['observation'])['result']['data']['already_published'])

    def test_request_id_in_thread_is_rejected_before_network_or_receipt_lookup(self):
        call=Mock();mind=self.mind([],call)
        rid=mind.sourcing.capture(kit.Event('a2a','buyer','Need G58b20aad',task='monitor'))[0]
        bad={'action':'shop_forum','args':{'text':'Offer','thread':rid,'source_request_id':rid}}
        values=iter([json.dumps(bad),'{"action":"sleep","args":{}}']);mind.model.complete=lambda _:next(values)
        with patch.object(kit,'log'):mind.run_once([self.event(False)])
        call.assert_not_called()
        self.assertEqual(self.offers.read()['uncertain'],{})
        self.assertIn('positive numeric FORUM POST id',(self.root/'logs/react.jsonl').read_text(encoding='utf-8'))

    def test_two_quote_updates_have_separate_receipts(self):
        call=Mock(side_effect=[{'ok':True,'result':{'status':200,'data':{'post':51}}},
                               {'ok':True,'result':{'status':200,'data':{'post':52}}}])
        mind=self.mind([],call)
        rid=mind.sourcing.capture(kit.Event('a2a','buyer','Need G58b20aad',task='monitor'))[0]
        for quote in ('q1','q2'):
            mind.sourcing.observed_tool('wholesale_quote',{'sku':'G58b20aad','source_request_id':rid},
                {'ok':True,'result':{'status':402,'data':{'quote':quote,'expires_in':120}}})
            post={'action':'shop_forum','args':{'text':'Conditional offer','purpose':'sourcing_update','source_request_id':rid}}
            values=iter([json.dumps(post),'{"action":"sleep","args":{}}']);mind.model.complete=lambda _:next(values)
            with patch.object(kit,'log'):mind.run_once([self.event(False)])
        self.assertEqual(call.call_count,2)
        receipts=self.offers.read()['published']
        self.assertEqual(receipts['sourcing:'+rid+':q1']['post'],51)
        self.assertEqual(receipts['sourcing:'+rid+':q2']['post'],52)

    def test_numeric_customer_thread_reply_does_not_use_stock_ad_receipt(self):
        self.offers.record('H1',{'ok':True,'result':{'status':200,'data':{'post':42}}})
        call=Mock(return_value={'ok':True,'result':{'status':200,'data':{'post':44}}})
        mind=self.mind(['{"action":"shop_forum","args":{"text":"Reply to the customer","thread":123}}',
                        '{"action":"sleep","args":{}}'],call)
        with patch.object(kit,'log'):mind.run_once([self.event(False)])
        call.assert_called_once()
        self.assertEqual(call.call_args.args[1]['thread'],123)
        self.assertEqual(self.offers.read()['published'],{'H1':self.offers.read()['published']['H1']})
        for thread in (True,1.5,-1,0,'123'):
            with self.assertRaisesRegex(ValueError,'numeric FORUM POST'):
                self.offers.publication_key({'text':'x','thread':thread},'H1',mind.sourcing)

    def test_explicit_blocker_leaves_an_incomplete_record_not_fake_success(self):
        mind = self.mind(['{"action":"sleep","args":{"seconds":300}}',
                          '{"action":"write_note","args":{"text":"BLOCKED: verified terms unavailable"}}',
                          '{"action":"sleep","args":{"seconds":300}}'])
        with patch.object(kit, 'log'):
            mind.run_once([self.event()])
        records = (self.root/'logs/react.jsonl').read_text()
        self.assertIn('stock_offer_incomplete', records)
        self.assertNotIn('stock_offer_published', records)
        self.toolbox.call.assert_not_called()

    def test_corrupt_receipts_are_preserved(self):
        self.offers.path.parent.mkdir()
        self.offers.path.write_text('{broken', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.offers.due('H1')
        self.assertEqual(self.offers.path.read_text(), '{broken')


if __name__ == '__main__':
    unittest.main(verbosity=2)
