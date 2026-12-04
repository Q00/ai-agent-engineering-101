"""Real signer admission with synthetic quotes; zero live transfers or model calls."""
from copy import deepcopy
import threading
import unittest
from unittest.mock import patch
from strategy.purchase_quality import check, payment_problem
from role_runtime import AuditedSigner, BudgetedSigner, kit


def handoff():
    return {'checked_at':10752,'evidence':{'market_clock':{'market_at':10000,'local_at':10742}},
            'quote':{'qty':1,'observed_at':10750,'expires_at_local':10870,
                     'response':{'quote':'synthetic','units':[{'sku':'TEST','grade':'B','kind':'food',
                         'expires_at':10010+172800+20}],
                         'pay':{'to':'0x'+'3'*40,'wei':str(100*kit.maroo.CREDIT_WEI),'data':'0xab'}}}}


class QualityTests(unittest.TestCase):
    def test_actual_unit_grade_not_catalog_or_certificate_controls_admission(self):
        for grade in ('C',None,'','D',True):
            h=handoff();u=h['quote']['response']['units'][0];u.update(grade=grade,cert={'grade':'A'})
            self.assertEqual(check(h,10752)['reason'],'quality_grade')
        h=handoff();del h['quote']['response']['units'][0]['grade']
        self.assertEqual(check(h,10752)['reason'],'quality_grade')
        for grade in ('A','B'):
            h=handoff();h['quote']['response']['units'][0].update(grade=grade,cert={'grade':None})
            self.assertEqual(check(h,10752)['status'],'accepted')

    def test_second_unit_of_a_held_product_must_be_no_worse_in_grade_and_may_cost_more(self):
        def lot(grade,cost,held):
            h=handoff();h['quote']['response']['units'][0].update(grade=grade,cost=cost);h['held']=held;return check(h,10752)
        mine=[{'sku':'TEST','grade':'B','cost':9399},{'sku':'OTHER','grade':'A','cost':100}]
        self.assertEqual(lot('B',9034,mine)['status'],'accepted')          # 2026-12-01 rice: 9,399 then 9,034
        self.assertEqual(lot('A',9398,mine)['status'],'accepted')
        # 2026-12-04: the price of a second unit is left to the purchase cap (eggs held at 5,886, quoted 6,680, selling at 9,030).
        self.assertEqual(lot('B',9399,mine)['status'],'accepted')
        self.assertEqual(lot('A',12000,mine)['status'],'accepted')
        both=mine+[{'sku':'TEST','grade':'A','cost':16470}]
        self.assertEqual(lot('B',9000,both)['reason'],'quality_rebuy_grade','an A is held: a B is a worse lot')
        self.assertEqual(lot('A',99999,both)['status'],'accepted','as good as the best held unit')
        # Nothing of this product in stock, or a shop with no stock at all: the rule does not apply.
        self.assertEqual(lot('B',99999,[{'sku':'OTHER','grade':'A','cost':100}])['status'],'accepted')
        self.assertEqual(lot('B',99999,[])['status'],'accepted')
        # Holdings we cannot read are not "none": stop and refresh instead of paying.
        for bad in ([{'sku':'TEST','grade':None,'cost':9399}],[{'sku':'TEST','grade':'B','cost':None}]):
            self.assertEqual(lot('B',9000,bad),{'status':'blocked','reason':'quality_rebuy_unverified'})
        h=handoff();h['held']=mine
        self.assertEqual(check(h,10752)['reason'],'quality_rebuy_unverified','a lot without a cost cannot be compared')
        from strategy.handoff import execution_context
        ctx=execution_context({'units':[{'id':'u','sku':'TEST','grade':'B','cost':9399,'available':True}]},10752)
        self.assertEqual(ctx['held'],[{'sku':'TEST','grade':'B','cost':9399}])
        self.assertIsNone(execution_context({'round':4},10752)['held'])
        from strategy.purchased import preparation_rejection
        self.assertTrue(preparation_rejection({'action':'shop_purchase','observation':{'ok':False,'error':'Purchase blocked by local policy: quality_rebuy_price'}}))

    def test_clock_offset_exact_48h_boundary_unknown_and_mixed_lot(self):
        h=handoff()
        self.assertEqual(check(h,10752)['status'],'accepted','host clock is 742 seconds ahead')
        self.assertEqual(check(h,10772)['reason'],'quality_food_48h')
        self.assertEqual(check(h,10773)['reason'],'quality_food_48h')
        bad=deepcopy(h);bad['quote']['response']['units'][0]['expires_at']=10010+36*3600
        self.assertEqual(check(bad,10752)['reason'],'quality_food_48h')
        for expiry in (None,True,'999999',float('nan'),float('inf'),0):
            bad=deepcopy(h);bad['quote']['response']['units'][0]['expires_at']=expiry
            self.assertEqual(check(bad,10752)['reason'],'quality_expiry_unknown')
        bad=deepcopy(h);bad['evidence']['market_clock']={}
        self.assertEqual(check(bad,10752)['reason'],'quality_clock_unverified')
        self.assertEqual(check(h,12000)['reason'],'quality_clock_unverified')
        h['quote']['qty']=2;h['quote']['response']['units'].append({'grade':'C','kind':'goods'})
        self.assertEqual(check(h,10752)['reason'],'quality_grade')
        h['quote']['qty']=1;h['quote']['response']['units']=[{'grade':'B','kind':'goods','expires_at':None}]
        self.assertEqual(check(h,10752)['status'],'accepted','goods do not require food expiry')
        h['quote']['response']['units'][0].pop('kind')
        self.assertEqual(check(h,10752)['reason'],'quality_kind_unknown')

    def test_quality_denial_is_not_a_payment_record(self):
        from strategy.purchased import preparation_rejection
        from strategy.purchase_quality import QUALITY_CODES
        for code in QUALITY_CODES:
            row={'action':'shop_purchase','observation':{'ok':False,
                'error':'Purchase blocked by local policy: '+code}}
            self.assertTrue(preparation_rejection(row))
        # Until 2026-12-01 an unlisted gate text was treated as an unknown wallet action; one such row froze
        # reconciliation. Any text behind the gate's own prefix is pre-wallet; other failures still are not.
        row['observation']['error']='Purchase blocked by local policy: invented_failure'
        self.assertTrue(preparation_rejection(row))
        row['observation']['error']='invented_failure'
        self.assertFalse(preparation_rejection(row))

    def signer(self):
        s=object.__new__(AuditedSigner)
        s.keys={'shop':object()};s.caps={};s.url='http://fixture.invalid';s.audit_lock=threading.RLock()
        return s

    def test_signer_rechecks_elapsed_shelf_life_after_tool_start_before_transfer(self):
        s=self.signer();h=handoff()
        with patch('role_runtime.time.time',return_value=10752):
            cap=BudgetedSigner(s,100,h).grant('shop_purchase',{'wallet':['pay'],'identity':['shop']},120)
        # A generated tool cannot relax the snapshot attached to its capability.
        h['quote']['response']['units'][0]['expires_at']=999999999
        pay=dict(h['quote']['response']['pay']);pay['data']='0xab'
        req=dict(pay,role='shop',op='pay',cap=cap)
        with patch('role_runtime.time.time',return_value=10772),patch.object(kit.maroo,'pay') as transfer:
            with self.assertRaisesRegex(PermissionError,'quality_food_48h'):s.do(req)
            transfer.assert_not_called()
        self.assertEqual(s.revoke_audited(cap),([],0))

    def test_signer_binds_exact_quote_payment_and_valid_ab_can_transfer(self):
        s=self.signer();h=handoff();pay=h['quote']['response']['pay']
        with patch('role_runtime.time.time',return_value=10752):
            cap=BudgetedSigner(s,100,h).grant('shop_purchase',{'wallet':['pay'],'identity':['shop']},120)
            req=dict(pay,role='shop',op='pay',cap=cap)
            with patch.object(kit.maroo,'pay',return_value='synthetic-tx') as transfer:
                for change in ({'role':'buyer'},{'data':'0xcd'},{'wei':'1'},{'to':'0x'+'4'*40}):
                    with self.assertRaisesRegex(PermissionError,'quality_payment_quote_mismatch'):s.do(dict(req,**change))
                transfer.assert_not_called()
                self.assertEqual(s.do(req),'synthetic-tx');transfer.assert_called_once()
        h['quote']['response']['units'][0].update(kind='goods',expires_at=None)
        self.assertEqual(payment_problem(h,req,10870),'quality_quote_expired')
        h['quote']['response']['units'][0]['grade']='C'
        with patch('role_runtime.time.time',return_value=10752):
            with self.assertRaisesRegex(PermissionError,'quality_grade'):
                BudgetedSigner(s,100,h).grant('shop_purchase',{'wallet':['pay'],'identity':['shop']},120)
