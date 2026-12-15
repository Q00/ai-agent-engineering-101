"""Independent candidate check: real permanent SIGNED journal + verified exact sold-unit cache must not block quote.
Fixture HTTP only; no payment, no actual journal/state writes. Test automatically follows installed native bytes.
"""
import json,pathlib,shutil,sys,tempfile,types,unittest,os,httpx
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[2];HERE=pathlib.Path(__file__).resolve().parent
class SoldJournal(unittest.TestCase):
 def test_verified_sold_permanent_signed_record_allows_unpaid_quote(self):
  raw=(ROOT/'tools/safe_restock_100/logic.py').read_bytes();sku='Gee21123c'
  with tempfile.TemporaryDirectory(dir=str(HERE))as t:
   root=pathlib.Path(t);(root/'demand_checkout_records').mkdir();shutil.copy(ROOT/'demand_checkout_records'/f'{sku}.json',root/'demand_checkout_records'/f'{sku}.json')
   path=root/'evaluation/recurring-trade-100';path.mkdir(parents=True);shutil.copy(HERE/'VERIFIED_SOLD_UNITS.json',path/'VERIFIED_SOLD_UNITS.json')
   quote={'quote':'quote-fixture-parent','total':5000,'goods':5000,'storage':0,'units':[{'sku':sku,'unit':'u-parent-new-fixture','kind':'food','expires_at':__import__('time').time()+86400}], 'pay':{'wei':str(5000*10**15),'to':'0x'+'44'*20,'data':'0xab'}}
   class R:
    def __init__(self,code,body):self.status_code=code;self.body=body
    def json(self):return json.loads(json.dumps(self.body))
   def get(url,**kw):
    if url.endswith('/api/inventory'):return R(200,{'units':[]})
    if url.endswith('/api/chain'):return R(200,{'credit_wei':10**15})
    raise AssertionError('unexpected GET')
   def post(url,**kw):
    self.assertTrue(url.endswith('/api/supply'));return R(402,quote)
   class Kit:
    testing=False;market='https://fixture.invalid';name='kimchyoungman'
    def token(self,role):return 'fake-fixture-token'
    def pay(self,*a,**k):raise AssertionError('unpaid quote must never pay')
   ns={'__name__':'parent_native_fixture'};exec(compile(raw,'native_current.py','exec'),ns);ns['httpx']=types.SimpleNamespace(get=get,post=post)
   old=os.getcwd()
   try:
    os.chdir(root)
    pin=ROOT/'tools/.deprecated/safe_restock_100@5'
    if pin.exists():shutil.copytree(pin,root/'tools/.deprecated/safe_restock_100@5')
    with patch.object(httpx,'get',get),patch.object(httpx,'post',post):
     out=ns['run']({'sku':sku,'qty':1,'execute':False,'expected_resale_credits':11364,'gas_reserve_credits':171,'prior_settlement':None},Kit())
   finally:os.chdir(old)
   self.assertTrue(out.get('ok'),out)
if __name__=='__main__':unittest.main()
