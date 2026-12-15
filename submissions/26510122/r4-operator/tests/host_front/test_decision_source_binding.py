"""Mechanical original-text references preserve model choices and strict authority."""
from pathlib import Path
import json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/r4_operator_host'))
from decision_wire import expand
from conditional_checkout_host import source_fragments,typed_decision
ROW={'sku':'G40000001','grade':'C','price_credits':645,'min_price_credits':639,'name':'가상 초코바'}
TEXT='시장 등록 기한 기준이면 괜찮습니다. 조건 확인되면 결제서 부탁드려요.'
def decision():return {'a':'quote','i':0,'show':[[0,'match']],'t':['exact_sku','G40000001'],'alt':False,'ok':True,'c':[],'s':1}
class SourceBindingTests(unittest.TestCase):
    def test_selected_reference_copies_exact_politeness_without_paraphrase(self):
        text='G40000001 '+TEXT;parts=source_fragments(text)
        canonical,schema=expand(json.dumps(decision()),[ROW],parts)
        self.assertEqual(json.loads(canonical)['assent_span'],'조건 확인되면 결제서 부탁드려요.')
        self.assertEqual(schema,'compact-v2')
        parsed,_=typed_decision(canonical,text,[ROW]);self.assertEqual(parsed['action'],'conditional_quote')
    def test_unbound_boolean_float_and_negative_references_never_authorize(self):
        for value in [True,False,-1,1.0,99]:
            with self.subTest(value=value):
                d=decision();d['s']=value
                with self.assertRaisesRegex(ValueError,'unbound document permission reference'):expand(json.dumps(d),[ROW],source_fragments(TEXT))
    def test_fragments_are_not_automatic_permission(self):
        d=decision();d['s']=None
        canonical,_=expand(json.dumps(d),[ROW],source_fragments(TEXT))
        with self.assertRaisesRegex(ValueError,'missing structured document permission'):typed_decision(canonical,'G40000001 '+TEXT,[ROW])
    def test_negative_fragments_are_not_removed_or_chosen_by_the_tool(self):
        text='조회만 할게요. 결제서를 발급하지 마세요.'
        self.assertEqual(source_fragments(text),['조회만 할게요.','결제서를 발급하지 마세요.'])
        self.assertTrue(all(part in text for part in source_fragments(text)))
    def test_legacy_exact_substring_remains_supported(self):
        d=decision();d['s']='조건 확인되면 결제서 부탁드려요.'
        canonical,schema=expand(json.dumps(d),[ROW]);self.assertEqual(schema,'compact-v1')
        parsed,_=typed_decision(canonical,'G40000001 '+TEXT,[ROW]);self.assertEqual(parsed['action'],'conditional_quote')
if __name__=='__main__':unittest.main()
