"""Use profiles are retrieval evidence; they never certify fit or physical proof."""
import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"src/r4_operator_host"))
from inventory_roles import InventoryCandidates,open_index,classify_batch
from inventory_use_profiles import classify_profiles,VERSION

class Tests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'private/index.sqlite3'
  self.units=[{'sku':'G00000001','name':'가상 그래놀라 초코바 10개','category_path':['식품']},
              {'sku':'G00000002','name':'가상 칫솔 거치대','category_path':['욕실']}]
  class Classifier:
   def evaluate(_,evidence,questions,**kwargs):return {q['name']:('snacks' if q['name']=='G00000001' else 'bathroom') for q in questions}
  with open_index(self.path,write=True) as db:classify_batch(db,self.units,Classifier(),api_key='unused')
 def tearDown(self):self.temp.cleanup()
 def install(self):
  class Classifier:
   def evaluate(_,evidence,questions,**kwargs):return {q['name']:('granola_bar' if q['name']=='G00000001' else 'storage_holder') for q in questions}
  with open_index(self.path,write=True) as db:return classify_profiles(db,self.units,Classifier(),api_key='unused')
 def rows(self):return [{'sku':r['sku'],'name':r['name'],'grade':'C','price_credits':4010,'min_price_credits':3970} for r in self.units]
 def test_absent_nuts_still_retrieves_an_existing_shared_use_bar(self):
  self.install();rows=self.rows();selected,scope=InventoryCandidates(self.path).select('휴대할 견과류 추천',rows)
  self.assertIn(rows[0],selected);self.assertIs(selected[0],rows[0]);self.assertIn(rows[0]['sku'],scope['related_skus'])
  self.assertEqual(scope['stock_profiles'][rows[0]['sku']]['form'],'granola_bar')
 def test_toothbrush_holder_is_not_indexed_as_a_toothpaste_substitute(self):
  self.install();_,scope=InventoryCandidates(self.path).select('일반 치약',self.rows())
  self.assertNotIn('G00000002',scope.get('related_skus',[]))
 def test_stale_profile_cannot_expand_and_prices_are_not_cached(self):
  self.install();rows=self.rows();rows[0]['name']='바뀐 이름';selected,scope=InventoryCandidates(self.path).select('견과류',rows)
  self.assertNotIn('G00000001',scope.get('related_skus',[]))
  rows=self.rows();rows[0]['price_credits']=7777;selected,_=InventoryCandidates(self.path).select('견과류',rows)
  self.assertIs(selected[0],rows[0]);self.assertEqual(selected[0]['price_credits'],7777)
 def test_unchanged_profiles_do_not_call_model_and_private_fields_are_stripped(self):
  seen=[]
  class Classifier:
   def evaluate(_,evidence,questions,**kwargs):seen.append(evidence);return {q['name']:'none' for q in questions}
  units=[dict(r,price=123,family='private',wallet='private') for r in self.units]
  with open_index(self.path,write=True) as db:
   one=classify_profiles(db,units,Classifier(),api_key='unused');two=classify_profiles(db,units,Classifier(),api_key='unused')
  self.assertEqual(one['model_calls'],1);self.assertEqual(two['model_calls'],0)
  self.assertEqual(set(seen[0]['products']['G00000001']),{'name','category_path'})
if __name__=='__main__':unittest.main()
