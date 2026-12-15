"""Independent parent fixture tests; ACTUAL official wrapper bytes, no production tool execution or source edits."""
from pathlib import Path
import sys,json,unittest,time
from unittest.mock import patch
T=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(T/'tests'))
sys.argv=[sys.argv[0],'--receipt',str(T/'logs/OFFICIAL_FORGE_RECEIPT.json')]
import test_official_wrapper as ow
from eth_account._utils.legacy_transactions import Transaction
from eth_account import Account
tq=ow.tq
ORIGINAL_RUN=tq.subprocess.run
class ParentNative(ow.OfficialWorker):
 def base_call(self,name,args):
  def dispatch(argv,*a,**kw):
   argv=list(argv)
   if len(argv)>2 and Path(argv[2]).name=='worker_shim.py':argv[2]=str(T/'tests/parent_malformed_worker_shim.py')
   return ORIGINAL_RUN(argv,*a,**kw)
  with patch.object(tq.subprocess,'run',dispatch):return super().base_call(name,args)
 def test_actual_signed_raw_matches_validated_preintent_ledger_confirmation(self):
  out=self.call();self.assertEqual(out.get('result',{}).get('state'),'SETTLED',out)
  raw=self.rpc.raws[0];tx=Transaction.from_bytes(raw).as_dict()
  pre=json.loads((self.root/tq.cr.PREINTENT_DIR/f'restock_intent_{tq.B}.c1.json').read_text())
  val=json.loads((self.root/tq.cr.PREINTENT_DIR/f'demand_validation_{tq.B}.c1.json').read_text())
  c=tq.rg.RecurringLedger(self.root).connect();c.row_factory=tq.sqlite3.Row
  row=dict(c.execute('select * from intents').fetchone());c.close()
  self.assertEqual('0x'+tx['to'].hex(),pre['to'].lower())
  self.assertEqual(tx['value'],int(pre['wei']))
  self.assertEqual('0x'+tx['data'].hex(),pre['data'])
  self.assertEqual(row['data_hex'],pre['data'])
  self.assertEqual(Account.recover_transaction(raw).lower(),self.key.address.lower())
  ids=[val['quote_id'],pre['quote_id'],row['quote_id'],self.mk()['confirmed'][0]['quote'],out['result']['quote_id']]
  self.assertEqual(len(set(ids)),1)
  self.assertEqual(self.quote_issues(),1)
  unit=self.mk()['inventory'][0]
  self.assertEqual((unit['unit'],unit['sku'],unit['grade'],unit['kind']), (val['unit'],tq.B,val['grade'],val['kind']))
  self.assertEqual(unit['expires_at'],val['expires_at'])
  for _ in range(2):self.call()
  self.assertEqual(len(self.rpc.raws),1);self.assertEqual(self.quote_issues(),1)
  print('PARENT_SIGNED_RAW_PROOF',json.dumps({'qid_chain':ids,'value':tx['value'],'to':pre['to'],'data':pre['data'],'unit':unit['unit'],'grade':unit['grade'],'expires_at':unit['expires_at'],'raw_sends':len(self.rpc.raws),'quote_issues':self.quote_issues()}))
 def test_malformed_authenticated_quote_zero_intent_zero_pay(self):
  cases=[('qid_empty',{'quote':''}),('qid_dict',{'quote':{'bad':1}}),('total_bool',{'total':True}),('units_empty',{'units':[]}),('unit_wrong_sku',{'units':[{'sku':tq.A,'unit':'u-new0000000','kind':'food','grade':'A','expires_at':time.time()+86400}]}),('pay_wei_mismatch',{'pay':{'to':tq.TO,'wei':'1','data':tq.DATA}}),('pay_data_malformed',{'pay':{'to':tq.TO,'wei':str(6000*tq.rg.CREDIT_WEI),'data':{'bad':1}}}),('quote_expired_product_live',{'expires_at':time.time()-1}),('quote_expiry_bool',{'expires_at':True})]
  for name,body in cases:
   with self.subTest(name=name):
    self.set_market(response_patch=body)
    out=self.call()
    self.assertNotEqual(out.get('result',{}).get('state'),'SETTLED',out)
    self.assertEqual(self.rpc.raws,[],out);self.assertEqual(self.mk()['confirmed'],[])
    self.assertEqual(list((self.root/tq.cr.PREINTENT_DIR).glob('restock_intent_*')),[],out)
    self.assertEqual(list((self.root/tq.cr.PREINTENT_DIR).glob('demand_validation_*')),[],out)
    print('PARENT_MALFORMED_ZERO',name,json.dumps(out,default=str))
if __name__=='__main__':
 suite=unittest.TestSuite(ParentNative(n) for n in ('test_actual_signed_raw_matches_validated_preintent_ledger_confirmation','test_malformed_authenticated_quote_zero_intent_zero_pay'))
 result=unittest.TextTestRunner(verbosity=2).run(suite);sys.exit(not result.wasSuccessful())
