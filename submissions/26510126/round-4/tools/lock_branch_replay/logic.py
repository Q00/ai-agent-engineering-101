import json,time,os,base64,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx

def run(args,kit):
 root=Path.cwd(); spec=importlib.util.spec_from_file_location('candidate_replay',root/'test_handler_choice_logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 p=root/'test_lock_branch';p.mkdir(exist_ok=True);(p/'archive/gen1-20261128').mkdir(parents=True,exist_ok=True);(p/'logs').mkdir(exist_ok=True)
 now=int(time.time()); ts=now-10810; unit={'unit':'u-test','sku':'G1234abcd','name':'테스트 상품','grade':'B','cost':1000,'expires_at':now+86400,'cert':None}; (p/'archive/gen1-20261128/cutover.json').write_text('{"held":[]}');(p/'prices.json').write_text('{}')
 class K:
  testing=False;market='https://fake.invalid';name='test';shop_url='https://test.invalid'
  def token(self,r):return 'x'
  def sign_jwt(self,obj,r):return 'a.'+base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip('=')+'.b'
 class R:
  def __init__(self,x):self.x=x
  def json(self):return self.x
  def raise_for_status(self):pass
 class Client:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R(ledger)
 results={};old=os.getcwd()
 try:
  os.chdir(p)
  for case in ['release','rise','settled','young']:
   issued=now-100 if case=='young' else ts
   Path('checkout_locks.json').write_text(json.dumps({'u-test':['co-test',issued]})); ledger=[{'seq':1,'kind':'settle','data':{'unit':'u-test'}}] if case=='settled' else []
   wallet=[{'wallet':'shop','ts':t,'tokrw':10+(1 if case=='rise' and t>ts+100 else 0)} for t in range(ts-20,now+1,60)];Path('logs/wallet.jsonl').write_text('\n'.join(map(json.dumps,wallet)))
   with patch.object(httpx,'get',return_value=R({'units':[unit]})),patch.object(httpx,'Client',Client):
    out=m.run({'text':'G1234abcd 결제서 보내주세요','task_id':'test'},K())
   locks=json.loads(Path('checkout_locks.json').read_text()); signed=bool((out.get('data') or {}).get('checkout_jwt'));results[case]={'signed':signed,'lock':locks.get('u-test'),'reply':out.get('reply','')[:120]}
  results['pass']=results['release']['signed'] and all(not results[k]['signed'] and results[k]['lock']==['co-test',now-100 if k=='young' else ts] for k in ['rise','settled','young'])
 finally:os.chdir(old)
 return results
