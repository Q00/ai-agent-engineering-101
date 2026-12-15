"""Single-inquiry lifecycle guards; isolated fakes do not test model semantics."""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

OP=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(OP/'src/r4_operator_host'),str(OP/'deploy/public_catalogue_runtime_compound_v1')]
import single_inquiry_host as single

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.raw=b'fixed-public-source'
        self.snapshot=hashlib.sha256(self.raw).hexdigest()
        self.stock=json.dumps({'schema':'outseop-r4.public-stock-state.v1','snapshot':self.snapshot,'observed_at':100,'valid_until':250,'rows':[]}).encode()
        self.document={'observed_at':100,'valid_until':250}
        self.catalogue=type('Catalogue',(),{'supplier':lambda _: (self.raw,self.document),'clock':lambda _:101})()
        self.prepared={'status':'ready','observed_at':100,'valid_until':250,'as_of':101,
            'snapshot_sha256':self.snapshot,'nodes':[{'id':0,'parent_id':None,'path':['생활용품']}],
            'columns':['sku','grade','name','node_id','price_credits','expires_at','available_units'],
            'rows':[['G00000001','B','합성 테스트 칫솔',0,1000,None,1]],
            'coverage':{'complete':True,'omitted':0},'unknown_attributes':['ingredients','pack_quantity']}
        self.operations=[]
        def worker(**kw):
            self.operations.append(kw['args']['op'])
            self.assertEqual(kw['snapshot'],self.raw);self.assertEqual(kw['stock'],self.stock)
            if kw['args']['op']=='prepare':return self.prepared
            refs=kw['args']['items']
            return {'status':'rendered','snapshot_sha256':self.snapshot,'reply':'검증된 합성 테스트 안내',
                    'products':[{'group_id':r['group_id'],'sku':r['sku'],'grade':r['grade'],'price_credits':r['price_credits']} for r in refs],
                    'payment_request':{'status':'not_issued'},'conditions_verified':False}
        self.worker=worker
    def model(self,selected=True):
        text='우유랑 치약도 같이 찾는데 가능하면 조건을 먼저 확인하고 싶어요'
        group={'source_span':'치약','category_id':0,'selected':[{'sku':'G00000001','grade':'B','price_credits':1000}] if selected else [],
               'status':'candidates' if selected else 'unverified','unverified_conditions':[]}
        class Model:
            calls=0
            def complete(obj,messages,**kwargs):
                obj.calls+=1
                return json.dumps({'groups':[group]})
        return text,Model()
    def answer(self,model,text):
        return single.ScopedSingleInquiry(self.catalogue,self.worker,Path('/unused'),provider='classroom').answer(text,model,timeout=40)
    def test_multi_item_text_has_one_call_and_only_prepare_render(self):
        text,model=self.model()
        with patch.object(single,'stock_bytes',return_value=self.stock):out=self.answer(model,text)
        self.assertEqual(model.calls,1);self.assertEqual(self.operations,['prepare','render'])
        self.assertEqual(out['payment_request'],{'status':'not_issued'})
        self.assertIn('조건 충족은 미확인',out['reply'])
    def test_empty_selection_is_rendered_without_second_model(self):
        text,model=self.model(False)
        with patch.object(single,'stock_bytes',return_value=self.stock):out=self.answer(model,text)
        self.assertEqual(model.calls,1);self.assertEqual(out['products'],[])
        self.assertIn('재고를 확인하지 못했습니다',out['reply'])
    def test_reservation_change_during_model_prevents_render(self):
        text,model=self.model()
        with patch.object(single,'stock_bytes',side_effect=[self.stock,b'changed']):
            with self.assertRaisesRegex(ValueError,'snapshot_changed'):self.answer(model,text)
        self.assertEqual(model.calls,1);self.assertEqual(self.operations,['prepare'])
    def test_stale_snapshot_never_calls_model(self):
        text,model=self.model();self.catalogue.clock=lambda:251
        with patch.object(single,'stock_bytes',return_value=self.stock):
            with self.assertRaisesRegex(ValueError,'cache_stale'):self.answer(model,text)
        self.assertEqual(model.calls,0);self.assertEqual(self.operations,[])
    def test_timeout_has_no_serial_fallback_or_render(self):
        class Model:
            calls=0
            def complete(obj,*args,**kwargs):obj.calls+=1;raise TimeoutError()
        model=Model()
        with patch.object(single,'stock_bytes',return_value=self.stock):
            with self.assertRaisesRegex(single.SelectionError,'timeout'):self.answer(model,'생활용품 있나요')
        self.assertEqual(model.calls,1);self.assertEqual(self.operations,['prepare'])

    def rotation(self,changed_name=False):
        text,model=self.model()
        old_unit={'sku':'G00000001','grade':'B','price_credits':1000,'name':'합성 테스트 칫솔',
                  'category_path':['생활용품'],'state':'available','expires_at':None}
        newer={'observed_at':101,'valid_until':251,'units':[dict(old_unit)]}
        if changed_name:newer['units'][0]['name']='다른 상품으로 변경'
        newraw=json.dumps(newer).encode()
        pair=json.dumps({'schema':'outseop-r4.public-stock-state.v1','snapshot':hashlib.sha256(newraw).hexdigest(),
                         'observed_at':101,'valid_until':251,'rows':[]}).encode()
        readings=iter([(self.raw,self.document),(newraw,newer)])
        self.catalogue.supplier=lambda:next(readings)
        self.catalogue.clock=lambda:102
        original=self.worker
        def rotated_worker(**kw):
            if kw['args']['op']=='prepare':return original(**kw)
            self.assertEqual(kw['snapshot'],newraw);self.assertEqual(kw['stock'],pair)
            self.operations.append('render')
            return {'status':'rendered','snapshot_sha256':hashlib.sha256(newraw).hexdigest(),
                    'reply':'새 관측에서 확인한 사실',
                    'products':[{'group_id':r['group_id'],'sku':r['sku'],'grade':r['grade'],'price_credits':r['price_credits']} for r in kw['args']['items']],
                    'payment_request':{'status':'not_issued'},'conditions_verified':False}
        self.worker=rotated_worker
        return text,model,pair
    def test_metadata_rotation_revalidates_selection_without_second_model(self):
        text,model,pair=self.rotation()
        with patch.object(single,'stock_bytes',side_effect=[self.stock,pair]):out=self.answer(model,text)
        self.assertEqual(model.calls,1);self.assertEqual(self.operations,['prepare','render'])
        self.assertNotEqual(out['snapshot'],out['decision_snapshot'])
    def test_changed_product_identity_during_rotation_is_rejected(self):
        text,model,pair=self.rotation(True)
        with patch.object(single,'stock_bytes',side_effect=[self.stock,pair]):
            with self.assertRaisesRegex(ValueError,'snapshot_changed'):self.answer(model,text)
        self.assertEqual(model.calls,1);self.assertEqual(self.operations,['prepare'])

    def test_decisions_capacity_uses_single_classroom_call_before_api(self):
        self.prepared['rows']=[['G'+format(i+1,'08x'),'B','합성 테스트 상품',0,1000,None,1] for i in range(201)]
        class Model:
            calls=0
            def complete(obj,*args,**kwargs):obj.calls+=1;return '{"groups":[]}'
        class Decisions:
            def evaluate(obj,*args,**kwargs):raise AssertionError('over-capacity API must not be called')
        model=Model()
        flow=single.ScopedSingleInquiry(self.catalogue,self.worker,Path('/unused'),provider='decisions',decisions_client=Decisions())
        with patch.object(single,'stock_bytes',return_value=self.stock):out=flow.answer('생활용품 있나요',model,timeout=40)
        self.assertEqual(model.calls,1);self.assertEqual(out['provider'],'classroom')
        self.assertEqual(self.operations,['prepare','render'])

if __name__=='__main__':unittest.main()
