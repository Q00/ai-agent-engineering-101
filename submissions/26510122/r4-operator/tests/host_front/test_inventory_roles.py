from pathlib import Path
import json,sqlite3,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/r4_operator_host'))
from inventory_roles import InventoryCandidates,VERSION,classify_batch,fingerprint,open_index

class InventoryRoleTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'index.sqlite3'
  self.rows=[{'sku':f'G{i:08x}','name':name,'grade':'C','price_credits':1000+i,'min_price_credits':900,
              'kind':'food','expires_at':None,'food_expiry_verified':False}
             for i,name in enumerate(['가상 샘물 2L 6병','가상 커피 10개','가상 버터 쿠키 10개','가상 의자 1개'],1)]
  with open_index(self.path,write=True) as db:
   for r,label in zip(self.rows,['water','coffee','snacks','furniture']):
    path=['가상 분류'];db.execute('INSERT INTO item VALUES (?,?,?,?,?,?,?)',(r['sku'],fingerprint(r['sku'],r['name'],path),r['name'],json.dumps(path),label,1,VERSION))
 def tearDown(self):self.tmp.cleanup()
 def test_literal_candidates_are_fresh_rows_not_cached_prices(self):
  selected,scope=InventoryCandidates(self.path).select('생수 있나요',self.rows)
  self.assertEqual(selected,[self.rows[0]]);self.assertIs(selected[0],self.rows[0]);self.assertFalse(scope['complete'])
 def test_lookup_does_not_interpret_negation_or_consent(self):
  selected,_=InventoryCandidates(self.path).select('커피는 빼고 생수 정보만, 구매하지 않음',self.rows)
  self.assertEqual({r['sku'] for r in selected},{self.rows[0]['sku'],self.rows[1]['sku']})
 def test_missing_or_changed_names_cannot_be_silently_omitted(self):
  rows=[dict(self.rows[0],name='새로운 상품명')]+self.rows[1:]
  selected,_=InventoryCandidates(self.path).select('커피',rows)
  self.assertIn(rows[0],selected)
 def test_unknown_search_falls_back_to_all_inventory(self):
  selected,scope=InventoryCandidates(self.path).select('볼링공',self.rows)
  self.assertEqual(selected,self.rows);self.assertTrue(scope['complete'])
 def test_compound_title_alternative_survives_a_different_primary_group(self):
  bar=dict(self.rows[2],sku='G00000005',name='가상 원데이그래놀라 초코바 10개세트X3',grade='C')
  nuts=dict(self.rows[0],sku='G00000006',name='가상 한줌견과 100봉')
  with open_index(self.path,write=True) as db:
   for row,label in [(bar,'sweets'),(nuts,'nuts')]:
    path=['가상 분류'];db.execute('INSERT INTO item VALUES (?,?,?,?,?,?,?)',(row['sku'],fingerprint(row['sku'],row['name'],path),row['name'],json.dumps(path),label,1,VERSION))
  rows=self.rows+[bar,nuts]
  selected,scope=InventoryCandidates(self.path).select('견과류 정보와 그래놀라 대안도 보여 주세요',rows)
  self.assertIn(bar,selected);self.assertIn(nuts,selected)
  self.assertIs(next(row for row in selected if row['sku']==bar['sku']),bar)
  excluded,_=InventoryCandidates(self.path).select('견과류만, 그래놀라는 제외',rows)
  self.assertIn(bar,excluded)  # The customer model interprets the exclusion.
  self.assertFalse(scope['complete'])

 def test_missing_index_falls_back_without_external_model(self):
  selected,_=InventoryCandidates(self.path.with_name('absent.sqlite3')).select('생수',self.rows)
  self.assertEqual(selected,self.rows)
 def test_exact_reference_is_retrieved_even_when_incidental_or_negative(self):
  selected,_=InventoryCandidates(self.path).select('G00000004는 제외하고 생수',self.rows)
  self.assertIn(self.rows[3],selected)
 def test_background_unchanged_titles_never_trigger_a_new_model_call(self):
  class NoCall:
   def evaluate(self,*a,**k):raise AssertionError('unchanged metadata must not call model')
  units=[{'sku':r['sku'],'name':r['name'],'category_path':['가상 분류']} for r in self.rows]
  with open_index(self.path,write=True) as db:
   out=classify_batch(db,units,NoCall(),api_key='unused')
  self.assertEqual(out['model_calls'],0)
 def test_new_metadata_goes_only_to_inventory_decision_role(self):
  observed=[]
  class Classifier:
   def evaluate(self,evidence,questions,**kwargs):
    observed.append(evidence);return {q['name']:'water' for q in questions}
  units=[{'sku':'G00000009','name':'가상 새 샘물','category_path':['식품'],'price_credits':999,'wallet':'never-send'}]
  with open_index(self.path,write=True) as db:out=classify_batch(db,units,Classifier(),api_key='unused')
  self.assertEqual(out['model_calls'],1)
  self.assertEqual(set(observed[0]['products']['G00000009']),{'name','category_path'})
 def test_removed_stock_is_never_restored_from_index(self):
  selected,_=InventoryCandidates(self.path).select('생수',self.rows[1:])
  self.assertNotIn(self.rows[0],selected)

 def test_actual_front_factory_attaches_the_candidate_role(self):
  import importlib.util
  from types import SimpleNamespace
  op=Path(__file__).resolve().parents[2]
  path=op/'src/r4_operator_host/front/run_front_edge.py'
  spec=importlib.util.spec_from_file_location('inventory_front_factory_test',path)
  module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  candidates=InventoryCandidates(self.path)
  from conditional_checkout_host import ConditionalCheckout
  factory=module.conditional_request_factory(lambda execute:SimpleNamespace(),SimpleNamespace(ConditionalCheckout=ConditionalCheckout),lambda *a,**k:None,candidates)
  lane=factory(None).conditional_checkout
  self.assertIs(lane.candidates,candidates)

 def test_exact_assembled_broker_class_uses_separate_inventory_budget(self):
  import ast
  from types import SimpleNamespace
  op=Path(__file__).resolve().parents[2]
  tree=ast.parse((op/'src/r4_operator_host/front/run_front_edge.py').read_text())
  assemble=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='assemble')
  cls=next(n for n in assemble.body if isinstance(n,ast.ClassDef) and n.name=='EdgeBudgetBroker')
  captured=[]
  class Base:
   def __init__(self,*args,**kwargs):captured.append(kwargs)
  ns={'broker':SimpleNamespace(Broker=Base)}
  exec(compile(ast.Module(body=[cls],type_ignores=[]),'actual-assembled-broker','exec'),ns)
  ns['EdgeBudgetBroker'](catalogue=SimpleNamespace(conditional_checkout=object()),seconds=40,model_seconds=30)
  self.assertEqual((captured[-1]['seconds'],captured[-1]['model_seconds']),(70,45))
  ns['EdgeBudgetBroker'](catalogue=SimpleNamespace(),seconds=40,model_seconds=30)
  self.assertEqual((captured[-1]['seconds'],captured[-1]['model_seconds']),(55,30))

if __name__=='__main__':unittest.main()
