"""Independent dynamic safety counterexamples of actual installed native bytes; fixture HTTP/payment only."""
import json,pathlib,types,tempfile,os,time,unittest,shutil,httpx
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[2];HERE=pathlib.Path(__file__).resolve().parent
class NativeSafety(unittest.TestCase):
 def exercise(self,resale=20000,expiry=None,deadline=None):
  raw=(ROOT/'tools/safe_restock_100/logic.py').read_bytes();ns={'__name__':'native_safety_fixture'};exec(compile(raw,'actual_native.py','exec'),ns)
  sku='Gee21123c';now=time.time();unit={'sku':sku,'unit':'u-safety-fixture','kind':'food','expires_at':now+86400 if expiry is None else expiry};paid=[];confirmed=[]
  body={'quote':'q-fixture','total':5000,'goods':5000,'storage':0,'units':[unit],'expires_at':now+600 if deadline is None else deadline,'pay':{'wei':str(5000*10**15),'to':'0x'+'44'*20,'data':'0xab'}}
  class Response:
   def __init__(self,code,data):self.status_code=code;self.data=data
   def json(self):return json.loads(json.dumps(self.data))
  def get(url,**kw):
   if url.endswith('/api/inventory'):return Response(200,{'units':[unit]if confirmed else[]})
   if url.endswith('/api/chain'):return Response(200,{'credit_wei':10**15})
   raise AssertionError('unexpected fixture GET')
  def post(url,**kw):
   self.assertTrue(url.endswith('/api/supply'))
   if 'quote'in kw['json']:confirmed.append(1);return Response(200,{'ok':True,'units':[unit]})
   return Response(402,body)
  class Kit:
   testing=False;market='https://fixture.invalid'
   def token(self,role):return 'fixture-token'
   def pay(self,*a,**kw):paid.append(1);return '0x'+'ab'*32
  ns['httpx']=types.SimpleNamespace(get=get,post=post)
  with tempfile.TemporaryDirectory(dir=HERE)as tmp:
   old=os.getcwd()
   try:
    os.chdir(tmp)
    pin=ROOT/'tools/.deprecated/safe_restock_100@5'
    if pin.exists():shutil.copytree(pin,pathlib.Path(tmp)/'tools/.deprecated/safe_restock_100@5')
    with patch.object(httpx,'get',get),patch.object(httpx,'post',post):
     out=ns['run']({'sku':sku,'qty':1,'execute':True,'expected_resale_credits':resale,'gas_reserve_credits':171,'mandate_id':'recurring-procurement-100-v1','max_tokrw':100,'go':True,'prior_settlement':None},Kit())
    paths=list(pathlib.Path(tmp).glob('restock_records/restock_intent_*.json'));intent=json.loads(paths[0].read_text())if paths else None
   finally:os.chdir(old)
  return out,paid,intent,now
 def test_nonpositive_net_rejected_before_any_intent_or_pay(self):
  out,paid,intent,_=self.exercise(resale=1);self.assertIn(out.get('reason'),('nonpositive_expected_net','fee_mismatch'));self.assertFalse(paid);self.assertIsNone(intent)
 def test_expired_food_rejected_before_any_intent_or_pay(self):
  out,paid,intent,_=self.exercise(expiry=time.time()-1);self.assertFalse(out.get('ok'));self.assertFalse(paid);self.assertIsNone(intent)
 def test_expired_quote_rejected_even_if_food_expiry_is_far_future(self):
  out,paid,intent,_=self.exercise(deadline=time.time()-1);self.assertFalse(out.get('ok'));self.assertFalse(paid);self.assertIsNone(intent)
 def test_fractional_quote_deadline_uses_actual_quote_not_food(self):
  deadline=time.time()+60.5;out,paid,intent,_=self.exercise(deadline=deadline);self.assertEqual(out.get('state'),'SETTLED',out);self.assertIs(type(intent['quote_expires_at']),int);self.assertLessEqual(intent['quote_expires_at'],int(deadline))
 def test_deadline_normalized_to_integer_at_most_120_seconds(self):
  out,paid,intent,now=self.exercise();self.assertEqual(out.get('state'),'SETTLED',out);self.assertEqual(len(paid),1);self.assertIs(type(intent['quote_expires_at']),int);self.assertLessEqual(intent['quote_expires_at'],int(now)+120)
if __name__=='__main__':unittest.main()
