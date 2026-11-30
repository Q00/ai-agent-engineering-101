"""Resale-derived caps, not arbitrary budget slices; all checks are offline."""
import json,tempfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import unittest
from strategy.buy_plan import pricing_cap,pricing_context,price_targets,valid_plan,constrain,effective_targets
from strategy.runtime import policy
from shop_flow import ShopFlow
from test_shop_flow import context,Model


class PricingTests(unittest.TestCase):
    def turnover_data(self):
        return {'observed_at':2000,'validation_batch':{'enabled':True},
                'fees':{'seller_bps':100,'seller_fixed':210},'rules':{'storage_per_day_bps':1200},
                'money':{'credit_wei':10**15,'gas_reserve_wei':2700*10**15},
                'gas_calculation':{'gas_price_wei':9*10**12,'gas_limit_bound':300000},
                'purchase_reconciliation':{'checked_at':2000,'single_unit_purchase_gas_units':[22806,22794]}}

    def test_verified_gas_forecast_does_not_reduce_wallet_reserve(self):
        data=self.turnover_data();original=deepcopy(data)
        costs=pricing_context(data)
        self.assertEqual(costs['gas_credits'],247)
        self.assertEqual(costs['profile'],'turnover-v1')
        self.assertEqual(data,original)
        for change in ('missing','stale','gas_price','sample'):
            d=deepcopy(data)
            if change=='missing':d.pop('purchase_reconciliation')
            if change=='stale':d['purchase_reconciliation']['checked_at']=1999
            if change=='gas_price':d['gas_calculation']['gas_price_wei']=1
            if change=='sample':d['purchase_reconciliation']['single_unit_purchase_gas_units']=[-1]
            self.assertEqual(pricing_context(d)['gas_credits'],2700,change)
        data['validation_batch']['enabled']=False
        self.assertNotIn('profile',pricing_context(data))
        self.assertEqual(pricing_context(data)['gas_credits'],2700)

    def test_only_consistent_inventory_gets_six_hour_forecast(self):
        data=self.turnover_data()
        data.update(units=[],errors=[],service={'unresolved':[]})
        data['money']['pending_outgoing_wei']=0
        data['validation_batch'].update(mode='held-skus',status='acquiring',held_units=0,held_sku_count=0)
        costs=pricing_context(data)
        self.assertEqual(costs['holding_seconds'],21600)
        p={'expected_sale_price':2300,'basis':'synthetic demand and catalog bound'}
        self.assertEqual(pricing_cap(p,costs),1655)
        self.assertEqual(pricing_cap(p,dict(costs,holding_seconds=86400)),1522)
        # Consistent owned stock, including a second unit of one SKU, keeps the six-hour forecast.
        d=deepcopy(data);d['units']=[{'sku':'a'},{'sku':'a'},{'sku':'b'}]
        d['validation_batch'].update(held_units=3,held_sku_count=2)
        self.assertEqual(pricing_context(d)['holding_seconds'],21600)
        d['validation_batch']['held_sku_count']=3
        self.assertEqual(pricing_context(d)['holding_seconds'],86400,'distinct count mismatch')
        for change in ('owned','reserved','pending','incident','missing_proof','count','blocked'):
            d=deepcopy(data)
            if change in ('owned','reserved'):d['units']=[{'available':change=='owned'}]
            if change=='pending':d['money']['pending_outgoing_wei']=1
            if change=='incident':d['errors']=['unresolved']
            if change=='missing_proof':d.pop('purchase_reconciliation')
            if change=='count':d['validation_batch']['held_units']=1
            if change=='blocked':d['validation_batch']['status']='blocked'
            self.assertEqual(pricing_context(d)['holding_seconds'],86400,change)
        for invalid in (True,21600.0,0,3600,172800):
            with self.assertRaises(ValueError):pricing_cap(p,dict(costs,holding_seconds=invalid))

    def test_pending_purchase_blocks_refill_then_another_sku_can_fill_the_next_slot(self):
        from strategy.validation_batch import status
        from strategy.reactive import save
        data=self.turnover_data()
        data.update(units=[],errors=[],service={'unresolved':[]},bootstrap={'checked_at':2000},
                    launch={'spent_credits':0},sales=[])
        data['money']['pending_outgoing_wei']=0
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            save(root/'agent.json',{'runtime':'four-role-shop-v1','purchase_validation':{
                'enabled':True,'mode':'held-skus','max_held_skus':5,'max_units_per_sku':1}})
            save(root/'state/shop/purchases.json',{})
            data['validation_batch']=status(root,data,2001)
            inputs=[{'id':str(i),'text':'want products x y','origin':'inbox','conversation':str(i),'at':2000,
                     'candidates':[{'sku':s,'list_price':5000} for s in ('x','y')]} for i in (1,2)]
            targets=price_targets([{'sku':s,'qty':1,'min_grade':'B','reason':'two inquiries',
                'pricing':{'expected_sale_price':2300,'basis':'bounded fixture'},
                'sources':[{'id':r['id'],'excerpt':'products'} for r in inputs]} for s in ('x','y')],
                inputs,pricing_context(data))
            save(root/'.local/buy-plan.json',{'schema':2,'id':'p','at':2000,'expires':9200,
                'baseline_spent':0,'baseline_purchases':[],'budget':150000,'targets':targets,
                'inputs':inputs,'pricing_context':pricing_context(data)})
            def evaluated(sku):
                data['validation_batch']=status(root,data,2001)
                data['catalog']={sku:{'estimate_basis':{'quote':'q','reference_price':2300}}}
                return constrain(root,{'inventory_analysis':{'max_supply_total_credits':150000,
                    'max_new_stock_cost_credits':150000,'max_units_per_run':5},
                    'purchase_handoff':{'quote':{'sku':sku,'response':{'quote':'q','total':1620,
                        'units':[{'sku':sku,'grade':'B'}]}}}},data,2001)
            first=evaluated('x')
            self.assertEqual(first['inventory_analysis']['max_units_per_run'],1)
            self.assertEqual(first['inventory_analysis']['max_supply_total_credits'],1655)
            self.assertEqual(first['purchase_profit_check']['status'],'within_cap')
            save(root/'state/shop/purchases.json',{'q':{'status':'paying','sku':'x','qty':1}})
            self.assertEqual(evaluated('y')['inventory_analysis']['max_supply_total_credits'],0)
            save(root/'state/shop/purchases.json',{'q':{'status':'confirmed','sku':'x','qty':1}})
            self.assertEqual(evaluated('y')['inventory_analysis']['max_supply_total_credits'],0,
                             'old empty inventory cannot authorize a second six-hour unit')
            data['purchase_reconciliation']['acquired_units']=1
            data['units']=[{'id':'received','sku':'x','available':False}]
            data['launch']['spent_credits']=1620
            second=evaluated('y')
            self.assertEqual(second['execution_pricing']['holding_seconds'],21600)
            self.assertEqual(second['inventory_analysis']['max_supply_total_credits'],1655)
            self.assertEqual(second['purchase_profit_check']['status'],'within_cap')
            self.assertEqual(evaluated('x')['inventory_analysis']['max_supply_total_credits'],0)

    def test_turnover_caps_reprice_existing_advice_without_inventing_revenue(self):
        data=self.turnover_data();costs=pricing_context(data)
        pricing={'expected_sale_price':13182,'basis':'observed same-grade sale'}
        expected=(13182-342-660-247)*10000//11200
        self.assertEqual(pricing_cap(pricing,costs),expected)
        old=dict(costs,gas_credits=2700);old.pop('profile')
        inputs=[{'candidates':[{'sku':'x','list_price':20000}]}]
        original=price_targets([{'sku':'x','min_grade':'B','pricing':pricing}],inputs,old)
        plan={'schema':2,'targets':original,'inputs':inputs}
        updated=effective_targets(plan,data)
        self.assertGreater(updated[0]['max_total_credits'],original[0]['max_total_credits'])
        self.assertEqual(updated[0]['pricing'],pricing)
        self.assertEqual(updated[0]['min_grade'],'B')
        self.assertEqual(plan['targets'],original)
        with self.assertRaises(ValueError):pricing_cap(pricing,dict(costs,profile='anything'))

    def test_old_valid_plan_gets_live_caps_but_cannot_enlarge_remaining_budget(self):
        data=self.turnover_data();data['launch']={'spent_credits':0}
        costs=pricing_context(data);old=dict(costs,gas_credits=2700);old.pop('profile')
        inputs=[{'id':str(i),'text':'want rice','origin':'inbox','conversation':str(i),'at':2000,
                 'candidates':[{'sku':'rice','list_price':22900}]} for i in (1,2)]
        targets=price_targets([{'sku':'rice','qty':1,'min_grade':'B','reason':'trial demand',
            'pricing':{'expected_sale_price':16000,'basis':'repeat demand'},
            'sources':[{'id':r['id'],'excerpt':'rice'} for r in inputs]}],inputs,old)
        plan={'schema':2,'id':'p','at':2000,'expires':9200,'baseline_spent':0,'baseline_purchases':[],
              'budget':150000,'targets':targets,'inputs':inputs,'pricing_context':old}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'.local').mkdir();(root/'state/shop').mkdir(parents=True)
            (root/'agent.json').write_text(json.dumps({'runtime':'four-role-shop-v1','purchase_validation':{
                'enabled':True,'max_total_acquired_units':16,'max_distinct_skus':8,'max_units_per_sku':2}}))
            (root/'state/shop/purchases.json').write_text('{}')
            path=root/'.local/buy-plan.json';path.write_text(json.dumps(plan));saved=path.read_bytes()
            self.assertIsNotNone(valid_plan(root,2001))
            for spent,grade in ((0,'B'),(149000,'B'),(0,'C'),(0,None)):
                data['launch']['spent_credits']=spent
                ctx={'inventory_analysis':{'max_supply_total_credits':150000,'max_new_stock_cost_credits':150000,'max_units_per_run':1},
                     'purchase_handoff':{'quote':{'sku':'rice','response':{'units':[{'grade':grade}]}}}}
                out=constrain(root,ctx,data,2001)
                expected=13020 if spent==0 else 1000
                self.assertEqual(out['inventory_analysis']['max_supply_total_credits'],expected if grade=='B' else 0)
                self.assertEqual(out['analyst_plan']['targets'][0]['direct_request_count'],2)
                self.assertEqual(out['execution_pricing']['gas_credits'],247)
            self.assertEqual(path.read_bytes(),saved)

            # An optimistic analyst estimate must not admit a 1%-only quote
            # after the generated evaluator finds a lower actual sale reference.
            data['launch']['spent_credits']=0
            data['catalog']={'rice':{'estimate_basis':{'quote':'actual','reference_price':12000}}}
            ctx={'inventory_analysis':{'max_supply_total_credits':150000,'max_units_per_run':1},
                 'purchase_handoff':{'quote':{'sku':'rice','response':{'quote':'actual','total':10000,
                                                                   'units':[{'grade':'B'}]}}}}
            out=constrain(root,ctx,data,2001)
            actual={'expected_sale_price':12000,'basis':'same-grade market sale'}
            self.assertLess(out['inventory_analysis']['max_supply_total_credits'],10000)
            self.assertGreaterEqual(pricing_cap(actual,dict(costs,min_profit_percent=1)),10000)
            self.assertEqual(out['inventory_analysis']['max_supply_total_credits'],pricing_cap(actual,costs))

    def test_resale_cap_accounts_for_fees_profit_risk_storage_and_gas(self):
        costs={'seller_bps':100,'seller_fixed':10,'storage_bps':100,'gas_credits':100}
        p={'expected_sale_price':20000,'basis':'discounted catalog estimate backed by repeated requests'}
        cap=pricing_cap(p,costs)
        # 20000 - 210 selling fees - 1000 profit - 1000 risk - 100 gas, then storage.
        self.assertEqual(cap,17690*10000//10100)
        self.assertLess(pricing_cap(p,dict(costs,gas_credits=500)),cap)
        self.assertLess(pricing_cap(dict(p,expected_sale_price=15000),costs),cap)
        inputs=[{'candidates':[{'sku':'x','list_price':20000}]}]
        target={'sku':'x','qty':1,'min_grade':'B','pricing':p,'max_total_credits':999999}
        self.assertEqual(price_targets([target],inputs,costs)[0]['max_total_credits'],cap)
        with self.assertRaises(ValueError):price_targets([dict(target,pricing=dict(p,expected_sale_price=20001))],inputs,costs)
        self.assertEqual(policy()['shop']['sales_first']['max_total_spend_credits'],150000)
        self.assertEqual(policy()['shop']['sales_first']['max_distinct_skus'],8)

    def test_quote_deadline_is_checked_after_model_latency(self):
        with tempfile.TemporaryDirectory() as tmp:
            flow=ShopFlow(tmp);c=context(2000);c['supply_timing']['closes_at_local']=2030
            box=type('Box',(),{'tools':{'shop_supply_quote':{'perm':{},'description':'synthetic'}}})()
            class Slow(Model):
                def complete(self,*a,**kw):
                    clock[0]=2031;return super().complete(*a,**kw)
            clock=[2000]
            with patch('shop_flow.time.time',side_effect=lambda:clock[0]):
                result=json.loads(flow.complete(Slow(),[{'role':'system','content':'fixture'}],box,c,{'stage':'ready'}))
            self.assertEqual(result['action'],'sleep')
            self.assertEqual(flow.state(2031)['quotes'],[],'expired model output cannot authorize a request')

    def test_plan_recomputes_caps_and_actual_grade_controls_execution_budget(self):
        costs={'seller_bps':100,'seller_fixed':10,'storage_bps':100,'gas_credits':100}
        inputs=[{'id':'request1','text':'want eggs','conversation':'c1','origin':'inbox','at':1000,
                 'candidates':[{'sku':'x','list_price':20000}]}]
        targets=price_targets([{'sku':'x','qty':1,'min_grade':'B','reason':'trial demand',
            'pricing':{'expected_sale_price':20000,'basis':'repeat demand'},
            'sources':[{'id':'request1','excerpt':'eggs'}]}],inputs,costs)
        plan={'schema':2,'id':'p1','at':1000,'expires':8200,'baseline_spent':0,'budget':150000,
              'targets':targets,'inputs':inputs,'pricing_context':costs}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'.local').mkdir();p=root/'.local/buy-plan.json'
            (root/'agent.json').write_text(json.dumps({'runtime':'four-role-shop-v1'}))
            p.write_text(json.dumps(plan));self.assertIsNotNone(valid_plan(root,1001))
            for grade,allowed in [('B',True),('C',False),(None,False)]:
                ctx={'inventory_analysis':{'max_supply_total_credits':150000,'max_units_per_run':1},
                     'purchase_handoff':{'quote':{'sku':'x','response':{'units':[{'grade':grade}]}}}}
                got=constrain(root,ctx,{'launch':{'spent_credits':0}},1001)
                self.assertEqual(got['inventory_analysis']['max_supply_total_credits'],
                    targets[0]['max_total_credits'] if allowed else 0)
            plan['targets'][0]['max_total_credits']+=1;p.write_text(json.dumps(plan))
            self.assertIsNone(valid_plan(root,1001),'Edited caps cannot bypass the resale-price calculation')

if __name__=='__main__':unittest.main()
