"""Offline price reviews: clock offset, six-hour cadence, floors, and immutable holds."""
from copy import deepcopy
import tempfile
from pathlib import Path
import unittest

from strategy.reactive import read, save
from strategy.runtime import inventory_seller_terms, policy
from strategy.sale_pricing import price_review
from customer_facts import offers
import test_clearance


class SalePricingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.unit,self.data,self.now=test_clearance.ClearanceTests().sample(0)
        self.unit.update(sku='rice',name='쌀',available=True)
        self.data.update(observed_at=self.now,errors=[],service={'unresolved':[]},units=[self.unit],
            catalog={'rice':{'list_price':15000}},
            purchase_reconciliation={'checked_at':self.now,'pending_outgoing_wei':0})
        self.config=policy()['shop']
        self.path=self.root/'.local/sale-price-reviews.json'
        save(self.root/'state/shop/reservations.json',{'u':{'checkout_jwt':'synthetic-immutable'}})
        self.snapshot(self.now)

    def snapshot(self,now,prices=(10000,11000,12000)):
        self.data['observed_at']=self.data['purchase_reconciliation']['checked_at']=now
        self.unit['grade_observed_at']=now
        raw={'observed_at':now,'restock_received_at':now,
             'raw':{'restock':{'round':4,'now':now-742},'ledger':[
                 {'seq':i+1,'kind':'settle','ts':now-742-10+i,
                  'data':{'sku':'rice','grade':'B','amount':price,'shop':'s'+str(i%2)}}
                 for i,price in enumerate(prices)]}}
        save(self.root/'state/shop/evidence_raw.json',raw)

    def terms(self,now):
        self.data['sale_price_reviews']=read(self.path,{})
        return inventory_seller_terms(self.unit,self.data,self.config,now)

    def test_market_reference_is_shared_by_customer_reply_and_review_runs_once_per_six_hours(self):
        signature=(self.root/'state/shop/reservations.json').read_bytes()
        self.assertEqual(price_review(self.root,self.data,self.now,self.config),['u'])
        self.assertEqual(self.terms(self.now)['opening_price'],11000)
        self.assertEqual(read(self.path)['u']['reference_price'],11000)
        before=self.path.read_bytes()
        self.snapshot(self.now+21599,prices=(8000,8500,9000))
        self.assertEqual(price_review(self.root,self.data,self.now+21599,self.config),[])
        self.assertEqual(self.path.read_bytes(),before)
        self.snapshot(self.now+21600)
        self.assertEqual(price_review(self.root,self.data,self.now+21600,self.config),['u'])
        terms=self.terms(self.now+21600)
        self.assertEqual(terms['opening_price'],10670)
        reply=offers([self.unit],[dict(terms,unit_id='u')],self.data,self.now+21600,True)
        self.assertEqual(reply[0]['price_credits'],10670)
        self.assertEqual(terms['price_review']['next_review_at'],self.now+43200)
        # A second poll neither discounts again nor rewrites an issued signature.
        self.assertEqual(price_review(self.root,self.data,self.now+21601,self.config),[])
        self.assertEqual((self.root/'state/shop/reservations.json').read_bytes(),signature)

    def test_rice_opens_at_a_high_price_buyers_really_paid_then_returns_to_the_ordinary_reference(self):
        # Owner, 2026-12-01: rice sells fast and one shop settles it at 17,900 while the lower median is 11,170.
        self.data['catalog']={'rice':{'name':'독도사랑 새청무 쌀 5kg','list_price':20900}}
        market=(11000,11200,17900,17900,11100,17900,10900,11300)   # latest five: lower median 11,300
        self.snapshot(self.now,prices=market)
        self.assertEqual(price_review(self.root,self.data,self.now,self.config),['u'])
        row=read(self.path)['u']
        self.assertEqual((row['price'],row['basis'],row['reference_price']),(17900,'premium_recent_high',11300))
        self.assertEqual(self.terms(self.now)['opening_price'],17900)
        # Unsold for six hours: the ordinary markdown takes it back to the ordinary reference.
        self.snapshot(self.now+21600,prices=market)
        price_review(self.root,self.data,self.now+21600,self.config)
        row=read(self.path)['u'];self.assertEqual((row['price'],row['basis']),(11300,'six_hour_markdown'))
        from strategy.sale_reference import premium_reference
        raw=read(self.root/'state/shop/evidence_raw.json');at=self.now+21600
        self.assertEqual(premium_reference(raw,'rice','B',at,3),17900)
        self.assertEqual(premium_reference(raw,'rice','B',at,4),11300,'a price only three buyers paid is not one four paid')
        self.assertIsNone(premium_reference(raw,'rice','A',at,3),'another grade has no such sales')
        # Two high sales are not enough; list price is the ceiling; other products are untouched.
        for prices,listing,name,expected in (((11000,17900,17900,11100,10900),20900,'쌀 5kg',11100),
                                              ((30000,30000,30000,11000,11100),20900,'쌀 5kg',20900),
                                              (market,20900,'크리넥스 24롤',11300)):
            self.path.unlink();self.data['catalog']={'rice':{'name':name,'list_price':listing}}
            self.snapshot(self.now,prices=prices);price_review(self.root,self.data,self.now,self.config)
            self.assertEqual(read(self.path)['u']['price'],expected,(prices,name))
        self.path.unlink();self.data['catalog']={'rice':{'name':'쌀 5kg','list_price':20900}}
        self.snapshot(self.now,prices=market)
        price_review(self.root,self.data,self.now,dict(self.config,premium={'enabled':False}))
        self.assertEqual(read(self.path)['u']['price'],11300)

    def test_floor_wins_over_cheap_market_price_and_24h_clearance_wins_over_cached_markup(self):
        self.snapshot(self.now,prices=(100,200,300))
        price_review(self.root,self.data,self.now,self.config)
        terms=self.terms(self.now)
        self.assertEqual(terms['opening_price'],terms['price_floor'])
        self.snapshot(self.now+86400)
        price_review(self.root,self.data,self.now+86400,self.config)
        terms=self.terms(self.now+86400)
        self.assertEqual(terms['clearance']['stage'],'holding_cost_recovery')
        self.assertEqual(terms['opening_price'],terms['price_floor'])

    def test_stale_grade_unverified_money_and_absent_clock_do_not_create_reviews(self):
        for change in ('grade','money','clock'):
            d=deepcopy(self.data)
            if change=='grade':d['units'][0]['grade_observed_at']-=121
            if change=='money':d['purchase_reconciliation']['pending_outgoing_wei']=1
            if change=='clock':
                raw=read(self.root/'state/shop/evidence_raw.json');raw.pop('restock_received_at')
                save(self.root/'state/shop/evidence_raw.json',raw)
            self.assertEqual(price_review(self.root,d,self.now,self.config),[],change)
            self.assertFalse(self.path.exists())

    def test_grade_change_rechecks_reference_and_expired_review_falls_back_to_current_floor(self):
        price_review(self.root,self.data,self.now,self.config)
        self.unit['grade']='C'
        self.assertEqual(price_review(self.root,self.data,self.now,self.config),['u'])
        self.assertIsNone(read(self.path)['u']['reference_price'],'B sales cannot price C stock')
        self.snapshot(self.now+21901)
        self.assertNotIn('price_review',self.terms(self.now+21901))


if __name__=='__main__':unittest.main()
