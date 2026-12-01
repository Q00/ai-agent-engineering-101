"""Offline initial-basket allowance tests. No market requests or payments."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'course_support'))
from initial_stock import InitialStock
import agent_kit as kit

class InitialStockTests(unittest.TestCase):
    def setUp(self):
        runtime=(ROOT/'.runtime').resolve();runtime.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=runtime,prefix='initial-stock-test-')
        self.root=Path(self.tmp.name);self.addCleanup(self.tmp.cleanup)
        (self.root/'logs').mkdir()
        self.config={'enabled':True,'limit':1000000}
        self.budget=InitialStock(self.root,self.config)

    def quote(self,sku='G11111111',amount=400000,qid='q1'):
        response={'quote':qid,'total':amount,'expires_in':120,'goods':amount,
                  'units':[{'unit':'unit-'+qid,'sku':sku,'kind':'goods'}]}
        with patch('initial_stock.time.time',return_value=100):
            self.budget.quoted({'purpose':'initial_stock','sku':sku,'qty':1},
                {'ok':True,'result':{'status':402,'data':response}},100)
        return {'purpose':'initial_stock','response':response,'max_total':500000}

    def test_demand_only_buy_requires_recent_matching_missing_item(self):
        from sourcing_queue import SourcingQueue
        self.budget.config = dict(self.config, require_customer_demand=True)
        args = self.quote()
        queue = SourcingQueue(self.root)
        with patch('initial_stock.time.time', return_value=110):
            with self.assertRaisesRegex(ValueError, 'active buyer'):
                self.budget.reserve(args)
            event = kit.Event('a2a', 'buyer', 'I want G11111111', task='example')
            args['demand_id'] = queue.capture(event)[0]
            queue.inventory([{'sku':'G11111111','unit':'existing','kind':'goods'}], set())
            with self.assertRaisesRegex(ValueError, 'existing stock'):
                self.budget.reserve(args)
            queue.inventory([], set())
            with patch('initial_stock.time.time', return_value=2010):
                with self.assertRaisesRegex(ValueError, 'stale'):
                    self.budget.reserve(args)
            self.assertEqual(self.budget.summary()['spent_or_reserved'], 0)
            self.budget.reserve(args)
            self.assertEqual(self.budget.read()['purchases']['q1']['demand_id'], args['demand_id'])

    def test_total_allowance_survives_restart_and_does_not_reset_from_sales(self):
        a=self.quote();b=self.quote('G22222222',400000,'q2');c=self.quote('G33333333',250000,'q3')
        with patch('initial_stock.time.time',return_value=110):
            self.budget.reserve(a);self.budget.reserve(b)
            restart=InitialStock(self.root,self.config)
            self.assertEqual(restart.summary()['remaining'],200000)
            with self.assertRaisesRegex(ValueError,'remaining'):restart.reserve(c)
            self.assertEqual(restart.summary()['spent_or_reserved'],800000)

    def test_modified_expired_unknown_and_large_quotes_do_not_reserve(self):
        args=self.quote();changed=copy.deepcopy(args);changed['response']['total']=1
        with self.assertRaisesRegex(ValueError,'modified'):self.budget.reserve(changed)
        with patch('initial_stock.time.time',return_value=221):
            with self.assertRaisesRegex(ValueError,'expired'):self.budget.reserve(args)
        large=self.quote('G33333333',500001,'large')
        with patch('initial_stock.time.time',return_value=110):
            with self.assertRaisesRegex(ValueError,'purchase limit'):self.budget.reserve(large)
        self.assertEqual(self.budget.summary()['spent_or_reserved'],0)

    def test_uncertain_outcome_retains_money_and_blocks_duplicate_sku(self):
        first=self.quote();second=self.quote(qid='q2')
        with patch('initial_stock.time.time',return_value=110):
            self.budget.reserve(first)
            self.budget.outcome(first,{'ok':False,'error':'timed out'})
            self.assertEqual(self.budget.summary()['remaining'],600000)
            with self.assertRaisesRegex(ValueError,'One unit per SKU'):self.budget.reserve(second)

    def test_proven_closed_window_before_payment_releases_reservation(self):
        args=self.quote()
        with patch('initial_stock.time.time',return_value=110):self.budget.reserve(args)
        self.budget.outcome(args,{'ok':True,'result':{'error':'wholesale closed'}})
        self.assertEqual(self.budget.summary()['remaining'],1000000)

    def test_finalization_is_not_owned_inventory_until_actual_unit_seen(self):
        args=self.quote()
        with patch('initial_stock.time.time',return_value=110):self.budget.reserve(args)
        self.budget.outcome(args,{'ok':True,'result':{'status':200,'tx_hash':'offline'}})
        self.assertEqual(self.budget.summary()['purchases'][0]['status'],'finalized')
        self.budget.inventory([])
        self.assertEqual(self.budget.summary()['purchases'][0]['status'],'finalized')
        self.budget.inventory([{'unit':'unit-q1'}])
        self.assertEqual(self.budget.summary()['purchases'][0]['status'],'inventory_verified')
        self.assertEqual(self.budget.summary()['remaining'],600000)

    def test_open_window_wakes_once_and_disabled_config_does_nothing(self):
        self.assertFalse(self.budget.window_due({'open':False,'opens_at':10}))
        self.assertTrue(self.budget.window_due({'open':True,'opens_at':10}))
        self.assertFalse(InitialStock(self.root,self.config).window_due({'open':True,'opens_at':10}))
        self.assertTrue(self.budget.window_due({'open':True,'opens_at':20}))
        self.assertFalse(InitialStock(self.root,{}).window_due({'open':True,'opens_at':20}))

    def test_mind_buys_authorized_basket_without_claiming_customer_acceptance(self):
        response=self.quote()['response']
        calls=[]
        def call(name,args):
            calls.append(name)
            if name=='wholesale_quote':return {'ok':True,'result':{'status':402,'data':response}}
            if name=='wholesale_buy':return {'ok':True,'result':{'status':200,'tx_hash':'offline'}}
            return {'ok':True,'result':{'status':200,'data':{'units':[{'unit':'unit-q1','sku':'G11111111','kind':'goods'}]}}}
        moves=iter([{'action':'wholesale_quote','args':{'purpose':'initial_stock','sku':'G11111111','qty':1}},
                    {'action':'wholesale_buy','args':{'purpose':'initial_stock','response':response,'max_total':400000}},
                    {'action':'market_snapshot','args':{'kind':'inventory'}},
                    {'action':'sleep','args':{}}])
        mind=kit.Mind(self.root,{'initial_stock':self.config,'max_steps':10},types.SimpleNamespace(complete=lambda _:json.dumps(next(moves))),
                      types.SimpleNamespace(tools={'wholesale_quote':{},'wholesale_buy':{},'market_snapshot':{}},listing=lambda:'fixture',call=call),
                      {'name':'offline','market':'https://offline.invalid','addresses':{'shop':'offline'}},['shop'])
        with patch.object(kit,'log'):mind.run_once([])
        self.assertEqual(calls,['wholesale_quote','wholesale_buy','market_snapshot'])
        self.assertEqual(mind.initial_stock.summary()['remaining'],600000)
        self.assertEqual(mind.initial_stock.summary()['purchases'][0]['status'],'inventory_verified')
        self.assertEqual(mind.sourcing.read()['requests'],{})

    def test_missing_purpose_cannot_bypass_initial_budget(self):
        args=self.quote();args.pop('purpose')
        with self.assertRaisesRegex(ValueError,'purpose:initial_stock'):self.budget.reserve(args)
        self.assertEqual(self.budget.summary()['remaining'],1000000)

    def test_exact_limit_is_allowed_but_another_credit_is_not(self):
        quotes=[self.quote('G11111111',500000,'q1'),self.quote('G22222222',500000,'q2'),self.quote('G33333333',1,'q3')]
        with patch('initial_stock.time.time',return_value=110):
            self.budget.reserve(quotes[0]);self.budget.reserve(quotes[1])
            with self.assertRaisesRegex(ValueError,'remaining'):self.budget.reserve(quotes[2])
        self.assertEqual(self.budget.summary()['remaining'],0)
        self.assertFalse(self.budget.window_due({'open':True,'opens_at':30}))

    def test_corrupt_or_changed_allowance_is_not_silently_reset(self):
        self.quote();before=self.budget.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'changed'):
            InitialStock(self.root,{'enabled':True,'limit':2000000}).summary()
        self.assertEqual(before,self.budget.path.read_bytes())
        self.budget.path.write_text('{broken',encoding='utf-8')
        with self.assertRaises(ValueError):self.budget.summary()
        self.assertEqual(self.budget.path.read_text(encoding='utf-8'),'{broken')

if __name__=='__main__':unittest.main(verbosity=2)
