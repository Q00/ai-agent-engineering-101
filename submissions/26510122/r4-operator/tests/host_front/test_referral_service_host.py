import json,sqlite3,tempfile,unittest,sys,time,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/r4_operator_host'))
from referral_service_host import ReferralCandidates,route_service,service_request,extract_selection,attach_selection

class Tests(unittest.TestCase):
 def test_only_typed_schema_routes_without_a_customer_model(self):
  calls=[]
  def original(self,args):calls.append('customer');return args
  def invoke(args):calls.append('service');return {'data':{'status':'available'}}
  route=route_service(original,invoke)
  for data in [None,{'schema':'r4.referral.v1'}, {'payload':{'schema':'other'}}]:route(None,{'data':data})
  result=route(None,{'data':{'payload':{'schema':'r4.referral.v1','action':'describe'}}})
  self.assertEqual(calls,['customer']*3+['service']);self.assertEqual(result['result']['data']['status'],'available')
 def test_live_audit_masks_secrets_without_changing_the_service_result(self):
  import sys
  sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'dashboard'))
  expected={'reply':'고객·재고 연결 서비스: available','data':{'status':'available'}}
  route=route_service(lambda *a:None,lambda data:expected)
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'audit.jsonl'
   route=route_service(lambda *a:None,lambda data:expected,p)
   result=route(type('Box',(),{})(),{'task_id':'internal-task','text':'권리코드 '+'x'*43,'data':{'payload':{'schema':'r4.referral.v1','action':'describe'},'signature':'secret'}})
   self.assertIs(result['result'],expected);audit=json.loads(p.read_text());self.assertNotIn('secret',p.read_text());self.assertNotIn('x'*43,p.read_text());self.assertEqual(audit['action'],'describe');self.assertEqual(p.stat().st_mode&0o777,0o600)
 def test_selection_is_removed_without_inventing_a_decision(self):
  raw,selected=extract_selection('{"a":"hold","ref":[0,"alternative"]}')
  self.assertEqual(json.loads(raw),{'a':'hold'});self.assertEqual(selected,[0,'alternative'])
  with self.assertRaises(ValueError):extract_selection('{"ref":0,"ref":1}')
 def test_missing_database_is_read_only_empty(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'missing.sqlite3';self.assertEqual(ReferralCandidates(p).read(time.time()),[]);self.assertFalse(p.exists())
 def test_expired_partner_and_offer_are_not_exposed_from_real_sqlite(self):
  now=time.time()
  value={'id':'a'*64,'partner':'0x'+'1'*40,'shop':'fixture','url':'https://fixture.invalid','sku':'G1234abcd','unit':'u-123456789abc','grade':'B','price_credits':30000,'until':now+60,'fee_bps':100,'fee_cap':1000,'stock_status':'partner_signed_offer_reconfirm_before_payment','name':'가상 라켓','category':'운동'}
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'state.sqlite3'
   with sqlite3.connect(p) as db:
    db.executescript('CREATE TABLE partner(wallet TEXT PRIMARY KEY,until REAL);CREATE TABLE offer(partner TEXT,id TEXT,until REAL,body TEXT);')
    db.execute('INSERT INTO partner VALUES(?,?)',(value['partner'],now+60));db.execute('INSERT INTO offer VALUES(?,?,?,?)',(value['partner'],value['id'],now+60,json.dumps(value)));db.commit()
   p.chmod(0o600);provider=ReferralCandidates(p);self.assertEqual(provider.read(now),[value]);self.assertEqual(provider.read(now+61),[])
   with sqlite3.connect(p) as db:db.execute('UPDATE partner SET until=?',(now-1,));db.commit()
   self.assertEqual(provider.read(now),[])
 def test_recommendation_never_shares_or_issues_a_checkout_and_rechecks_expiry(self):
  value={'id':'a'*64,'partner':'0x'+'1'*40,'shop':'fixture','url':'https://fixture.invalid','sku':'G1234abcd','unit':'u-123456789abc','grade':'C','price_credits':10000,'until':time.time()+60,'fee_bps':100,'fee_cap':1000,'stock_status':'partner_signed_offer_reconfirm_before_payment','name':'가상 라켓','category':'운동'}
  class Provider:
   fresh=True
   def read(self,now):return [value] if self.fresh else []
  provider=Provider();decision={'action':'hold','item':None,'allow_alternatives':True}
  result={'reply':'본점 재고 없음','data':{'payment_request':{'status':'not_issued'}}}
  self.assertTrue(attach_selection(result,decision,[0,'alternative'],[value],provider,time.time()))
  self.assertFalse(result['data']['partner_recommendation']['introduction_created']);self.assertNotIn('checkout_jwt',result['data'])
  provider.fresh=False;self.assertFalse(attach_selection(result,decision,[0,'alternative'],[value],provider,time.time()))
  provider.fresh=True;decision['allow_alternatives']=False;self.assertFalse(attach_selection(result,decision,[0,'alternative'],[value],provider,time.time()))
  decision['action']='conditional_quote';self.assertFalse(attach_selection(result,decision,[0,'match'],[value],provider,time.time()))
if __name__=='__main__':unittest.main()
