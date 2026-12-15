"""Hold-and-compare of two lots of one SKU: file moves only, no market, wallet or model."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

import quote_compare as qc
from shop_flow import ShopFlow


def record(qid,total,at=1000,sku='rice'):
    return {'status':'quoted','http_status':402,'sku':sku,'qty':1,'observed_at':at,'expires_at':at+120,
            'response':{'quote':qid,'total':total,'goods':total,'storage':0,'forum_fees':0,'expires_in':120,
                        'units':[{'unit':'u-'+qid,'sku':sku,'grade':'B','cost':total}]}}


class QuoteCompareTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        for folder in ('state/shop','.local'):(self.root/folder).mkdir(parents=True)
        self.put('agent.json',{'quote_compare':{'enabled':True,'trial_max_total_credits':5000}})
        self.put('state/shop/purchases.json',{})
        self.timing={'status':'estimated','open':True,'seconds_until_close':100,'opens_at_local':1600,
                     'local_minus_market_seconds':742}
        # Lot quality (grade, expiry) is the unchanged harness check; these tests cover the comparison.
        self.quality={'status':'ok'}
        check=patch('strategy.purchase_quality.check',side_effect=lambda handoff,now:dict(self.quality))
        check.start();self.addCleanup(check.stop)

    def put(self,name,data):(self.root/name).write_text(json.dumps(data))
    def get(self,name):return json.loads((self.root/name).read_text())

    def saved(self,rec,net):
        self.put('state/shop/supply_quote.json',rec)
        self.put('state/shop/evidence.json',{'catalog':{rec['sku']:{'expected_net_profit_credits':net,
            'estimate_basis':{'quote':rec['response']['quote']}}}})

    def handoff(self,rec,now,evaluated=True):
        q={'sku':rec['sku'],'qty':1,'observed_at':rec['observed_at'],'response':rec['response'],
           'remaining_seconds':rec['observed_at']+120-now,
           'evaluation_quote':rec['response']['quote'] if evaluated else None}
        return {'purchase_handoff':{'quote':q,'evidence':{}},'supply_timing':self.timing,
                'validation_batch':{'mode':'held-skus'}}

    def hold_first(self,net=300,total=3000):
        a=record('A',total);self.saved(a,net);ctx=self.handoff(a,1020)
        self.assertTrue(qc.want_second(self.root,ctx['purchase_handoff']['quote'],self.timing,0,1020))
        self.assertEqual(qc.prepare_hold(self.root,ctx,'rice',1021),'')
        return a

    def test_draws_again_only_for_a_fresh_evaluated_small_lot(self):
        a=record('A',3000);self.saved(a,300);q=self.handoff(a,1020)['purchase_handoff']['quote']
        for change in ('late','closing','expensive','unevaluated','disabled','off'):
            self.put('.local/quote-compare.json',{'disabled':{'at':1}} if change=='disabled' else {})
            self.put('agent.json',{'quote_compare':{'enabled':change!='off','trial_max_total_credits':5000}})
            quote=dict(q);timing=dict(self.timing)
            if change=='late':quote['remaining_seconds']=84
            if change=='closing':timing['seconds_until_close']=14
            if change=='expensive':quote['response']=dict(q['response'],total=5001)
            if change=='unevaluated':self.put('state/shop/evidence.json',{'catalog':{}})
            self.assertFalse(qc.want_second(self.root,quote,timing,0,1020),change)
            self.saved(a,300)
        self.put('agent.json',{'quote_compare':{'enabled':True,'trial_max_total_credits':5000}})
        self.put('.local/quote-compare.json',{'verified':True})
        self.assertTrue(qc.want_second(self.root,dict(q,response=dict(q['response'],total=20000)),self.timing,0,1020),
                        'price limit applies only until a restored quote has been paid once')

    def test_hold_moves_the_exact_unpaid_record_aside_and_refuses_anything_else(self):
        a=record('A',3000);self.saved(a,300);ctx=self.handoff(a,1020)
        self.assertIsNone(qc.prepare_hold(self.root,ctx,'rice',1021),'no comparison requested: ordinary rotation rules')
        qc.want_second(self.root,ctx['purchase_handoff']['quote'],self.timing,0,1020)
        self.assertIsNone(qc.prepare_hold(self.root,ctx,'eggs',1021),'another SKU is not a comparison draw')
        (self.root/'.local/wallet-attempts.jsonl').write_text(json.dumps({'id':'x','tool':'shop_purchase','state':'started','at':1010})+'\n')
        self.assertIn('First quote',qc.prepare_hold(self.root,ctx,'rice',1021))
        self.assertEqual(self.get('state/shop/supply_quote.json'),a,'a possibly paid quote is never moved')
        (self.root/'.local/wallet-attempts.jsonl').unlink()
        self.assertEqual(qc.prepare_hold(self.root,ctx,'rice',1021),'')
        self.assertEqual(self.get('state/shop/supply_quote.json')['status'],'held_for_comparison')
        self.assertEqual(self.get('.local/quote-compare.json')['active']['held'],a)

    def test_better_second_lot_is_kept_and_never_compared_again(self):
        self.hold_first(net=300)
        b=record('B',2800,at=1032);self.saved(b,500);ctx=self.handoff(b,1045)
        self.assertEqual(qc.review(self.root,ctx,1045)['reason'],'Comparison: first lot released (second_better)')
        self.assertEqual(self.get('state/shop/supply_quote.json'),b)
        state=self.get('.local/quote-compare.json')
        self.assertNotIn('active',state);self.assertEqual(state['trials'][-1]['second_net'],500)
        self.assertFalse(qc.want_second(self.root,ctx['purchase_handoff']['quote'],self.timing,0,1046))

    def test_worse_rejected_or_missing_second_lot_restores_the_first(self):
        for case in ('worse','rejected','bad_grade','rate_limited'):
            for name in ('.local/quote-compare.json','.local/shop-flow.json'):(self.root/name).unlink(missing_ok=True)
            a=self.hold_first(net=300)
            b=record('B',3300,at=1032)
            if case=='rate_limited':
                self.put('state/shop/supply_quote.json',{'status':'rate_limited','sku':'rice','qty':1,'observed_at':1032})
                ctx={'purchase_handoff':{'quote':None},'supply_timing':self.timing}
            else:
                self.saved(b,100);ctx=self.handoff(b,1045)
                if case=='rejected':
                    self.put('.local/shop-flow.json',{'evaluation':{'quote':'B','result':{'status':'rejected','reason':'over_max_total'}}})
                self.quality={'status':'rejected','reason':'quality_grade'} if case=='bad_grade' else {'status':'ok'}
            step=qc.review(self.root,ctx,1045);self.quality={'status':'ok'}
            self.assertIn('first lot restored',step['reason'],case)
            self.assertEqual(self.get('state/shop/supply_quote.json'),a,case)
            self.assertEqual(self.get('.local/quote-compare.json')['active']['stage'],'restored')
            self.assertIsNone(qc.review(self.root,self.handoff(a,1046),1046),'restored quote follows the ordinary flow')
            self.assertFalse(qc.want_second(self.root,self.handoff(a,1046)['purchase_handoff']['quote'],self.timing,0,1046))

    def test_second_still_being_evaluated_waits_and_an_expired_first_is_released(self):
        self.hold_first(net=300)
        b=record('B',3300,at=1032);self.put('state/shop/supply_quote.json',b)
        pending=self.handoff(b,1045,evaluated=False)
        self.assertIsNone(qc.review(self.root,pending,1045))
        self.assertIn('first_expired',qc.review(self.root,pending,1091)['reason'])
        self.assertEqual(self.get('state/shop/supply_quote.json'),b)
        # A worse second lot after the first can no longer be paid is simply kept.
        self.hold_first(net=300);self.saved(b,100)
        self.assertIn('released (first_better_first_expired)',qc.review(self.root,self.handoff(b,1095),1095)['reason'])
        self.assertEqual(self.get('state/shop/supply_quote.json'),b)

    def test_unresolved_request_or_in_flight_payment_is_never_overwritten(self):
        self.hold_first(net=300)
        self.put('state/shop/supply_quote.json',{'status':'uncertain','sku':'rice','qty':1,'observed_at':1032})
        self.assertIsNone(qc.review(self.root,{'purchase_handoff':{'quote':None}},1045))
        b=record('B',3300,at=1032);self.saved(b,100)
        self.put('state/shop/purchases.json',{'flow-B':{'status':'paying','quote':'B'}})
        self.assertIsNone(qc.review(self.root,self.handoff(b,1045),1045))
        self.assertEqual(self.get('state/shop/supply_quote.json'),b)

    def test_first_restored_purchase_verifies_or_disables_the_feature(self):
        for status,expect in (('confirmed','verified'),('uncertain_payment','disabled'),('paid_unconfirmed','disabled')):
            (self.root/'.local/quote-compare.json').unlink(missing_ok=True)
            a=self.hold_first(net=300)
            qc.review(self.root,{'purchase_handoff':{'quote':None}},1045)
            qc.purchase_result(self.root,{'status':'rejected','reason':'expired'})
            self.assertIn('active',self.get('.local/quote-compare.json'),'a refusal before payment decides nothing')
            qc.purchase_result(self.root,{'status':status,'quote':'A'} if status=='confirmed' else {'status':status,'request_id':'flow-A'})
            state=self.get('.local/quote-compare.json')
            self.assertNotIn('active',state);self.assertTrue(state.get(expect),status)
            self.assertEqual(state['trials'][-1]['paid'],'first')
            self.saved(a,300)
            self.assertEqual(qc.want_second(self.root,self.handoff(a,1020)['purchase_handoff']['quote'],self.timing,0,1020),
                             expect=='verified')

    def test_flow_offers_one_extra_draw_before_paying_then_pays(self):
        flow=ShopFlow(self.root);a=record('A',3000,at=1990);self.saved(a,300)
        ctx=self.handoff(a,2000)
        ctx.update({'analyst_plan':{'id':'p','targets':[{'sku':'rice'}]},
            'inventory_analysis':{'max_supply_total_credits':5000,'targets':[{'sku':'rice','needed':1}]}})
        prep={'stage':'ready','missing':[],'tool_repairs':[]}
        if True:
            step=flow.plan(ctx,prep,{'calls':[],'quotes':[]},2000)
            self.assertEqual((step['action'],step['args']),('shop_supply_quote',{'sku':'rice'}))
            waiting=flow.plan(ctx,prep,{'calls':[],'quotes':[],'quote_not_before':2004},2000)
            self.assertEqual(waiting['wait'],4)
            full={'calls':[],'quotes':[{'at':1995,'window':str(1600-742),'sku':'rice','status':'quoted'}]*3}
            (self.root/'.local/quote-compare.json').unlink()
            self.assertEqual(flow.plan(ctx,prep,full,2000)['action'],'shop_purchase','per-SKU draw limit reached')
            self.put('agent.json',{})
            self.assertEqual(flow.plan(ctx,prep,{'calls':[],'quotes':[]},2000)['action'],'shop_purchase')


if __name__=='__main__':unittest.main()
