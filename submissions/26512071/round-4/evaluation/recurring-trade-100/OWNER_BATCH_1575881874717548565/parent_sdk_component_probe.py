"""Independent fixture-only component verification; NOT production activation."""
import json,sys,time,tempfile,types,traceback
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
KIT=ROOT.parents[2]/'scripts/round4'
sys.path[:0]=[str(HERE),str(ROOT),str(KIT)]
import test_owner_batch as f
import owner_batch as ob
import native_transport as nt
import agent_kit,maroo
from eth_account import Account
from eth_utils import keccak

def exercise():
 with tempfile.TemporaryDirectory(dir=HERE) as td:
  db=Path(td)/'fixture.sqlite3';con=f.make_db(db,False);now=f.T0
  ob.install(con,ob.ORIGINAL_INIT_ID,{'fixture':True},now)
  nt.ensure_schema(con)  # Explicit supplementary fixture setup: install() currently omits it.
  ob.open_lease(con,'L1',2,now,600)
  n=ob.issue_nonce(con,'L1',f.CAT,f.DEM,now)
  did=ob.record_decision(con,f.decision('L1',n),now)
  signer_cls=nt.batch_signer(agent_kit.Signer,db,lambda:now)
  signer=signer_cls.__new__(signer_cls);signer.keys={'shop':maroo.Wallet(Account.create())};signer.caps={};signer.batch_ledger=nt.BatchLedger(db,lambda:now)
  cap=signer.grant(nt.BATCH_TOOL,{'wallet':['pay'],'identity':['shop'],'pay_limit':100000},100)
  events=[];units=[];nonce=[0]
  class Resp:
   def __init__(self,status,data):self.status_code=status;self.data=data
   def json(self):return self.data
  class HTTP:
   def get(self,url,**kw):
    if url.endswith('/api/chain'):return Resp(200,{'credit_wei':10**15})
    if url.endswith('/api/inventory'):return Resp(200,{'units':units[:]})
    raise AssertionError(url)
   def post(self,url,json,**kw):
    assert url.endswith('/api/supply')
    if 'sku' in json:
     idx=len([e for e in events if e[0]=='quote'])+1;u={'sku':json['sku'],'unit':'u-'+str(idx),'kind':'goods','grade':'A','expires_at':None};events.append(('quote','q'+str(idx)))
     return Resp(402,{'quote':'q'+str(idx),'total':1000,'goods':1000,'storage':0,'units':[u],'expires_at':now+90,'pay':{'to':'0x'+'44'*20,'wei':str(10**18),'data':'0xab'}})
    q=json['quote'];events.append(('confirm',q));units.append({'sku':'Gnew1','unit':'u-'+q[1:],'kind':'goods','grade':'A','expires_at':None});return Resp(200,{'ok':True})
  class K:
   market='https://fixture.invalid'
   def token(self,role):assert role=='shop';return 'fixture-only'
   def pay(self,to,wei,data,role):return signer.do({'cap':cap,'op':'pay','role':role,'to':to,'wei':wei,'data':data})
  def rpc(method,*args,**kwargs):
   if method=='eth_estimateGas':return hex(21000)
   if method=='eth_getTransactionCount':return hex(nonce[0])
   if method=='eth_gasPrice':return hex(10**9)
   if method=='eth_sendRawTransaction':
    h='0x'+keccak(bytes.fromhex(args[0][2:])).hex();events.append(('broadcast',h));nonce[0]+=1;return h
   if method=='eth_getTransactionReceipt':return {'status':'0x1'}
   raise AssertionError(method)
  try:
   with patch.object(maroo,'rpc',rpc),patch.object(agent_kit,'log',lambda *a:None):
    receipts=ob.run_batch(con,nt.NativeKit(K(),HTTP(),lambda:now),did,gas_reserve_credits=1,max_gas_wei=10**15,fresh_budget=lambda:{'fresh':True,'remaining_wei':ob.CAP_WEI},readiness=lambda *a:True,clock=lambda:now)
   assert len(receipts)==2
   assert [e[1] for e in events if e[0]=='quote']==[e[1] for e in events if e[0]=='confirm']==['q1','q2']
   assert len([e for e in events if e[0]=='broadcast'])==2
   return {'component_positive':True,'sdk':'actual agent_kit.Signer.do -> maroo.pay -> ephemeral real signatures / FakeRPC','receipts':receipts,'status':ob.ledger_status(con),'caveats':['Supplementary nt.ensure_schema fixture call required; production install omits it','readiness callback fixture=True, NOT real checkout producer proof','decision writer accepts caller text; no source-authenticity proof','No production execution or readiness claimed']}
  finally:con.close()
if __name__=='__main__':
 try:r=exercise()
 except Exception as e:r={'component_positive':False,'error':type(e).__name__+':'+str(e),'traceback':traceback.format_exc()}
 (HERE/'PARENT_SDK_COMPONENT_RESULT.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');print(json.dumps(r,indent=2));sys.exit(0 if r['component_positive'] else 1)
