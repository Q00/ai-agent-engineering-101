import fcntl,hashlib,json,os,time
from pathlib import Path
import httpx
B='https://market.ourolabs.ai/api/';R='https://rpc-testnet.maroo.io';F=Path('data/refunds.jsonl');C=Path('data/customers.jsonl')
SHOP='0x2df8766bac5cb2f82e7aa90553902c67a7e2080b'
ORDER='o-a7154d6cd71b';NAME='이윤수-97d1';PRICE=649000;QUOTE=584100;AMOUNT=PRICE-QUOTE;NET=642300
PAY_TX='0xbddb41a4ae76400690e61d3fa10f5095ccbc9ea7d316148670e9aecbe123cd87'
def record(f,**x):
 f.seek(0,2);f.write(json.dumps(dict(at=time.time(),**x),ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
def rpc(c,m,*p):
 r=c.post(R,json=dict(jsonrpc='2.0',id=1,method=m,params=list(p)));r.raise_for_status();return r.json().get('result')
def paid_row():
 try:rs=[json.loads(x) for x in C.read_text(encoding='utf-8').splitlines() if x.strip()]
 except FileNotFoundError:return None
 return next((r for r in rs if r.get('order')==ORDER and r.get('name')==NAME and r.get('price')==PRICE),None)
def payer(c,wei,at):
 t=rpc(c,'eth_getTransactionByHash',PAY_TX);rc=rpc(c,'eth_getTransactionReceipt',PAY_TX)
 if not t or not rc or int(rc['status'],16)!=1:return None,'payment_not_successful'
 if (t.get('to') or '').lower()!=SHOP or int(t['value'],16)!=NET*wei:return None,'payment_mismatch'
 b=rpc(c,'eth_getBlockByNumber',rc['blockNumber'],False)
 if not b or abs(int(b['timestamp'],16)-at)>120:return None,'payment_time_mismatch'
 return t['from'].lower(),None
def run(a,k):
 if a!={'op':'pay','order':ORDER,'amount':AMOUNT}:return {'ok':False,'error':'bad_args','expected':{'op':'pay','order':ORDER,'amount':AMOUNT}}
 if getattr(k,'testing',False):return {'ok':False,'error':'writes_disabled_in_test'}
 from eth_utils import to_checksum_address
 p=paid_row()
 if not p:return {'ok':False,'error':'paid_row_not_found'}
 with F.open('a+') as f:
  fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);f.seek(0);old=[json.loads(x) for x in f.read().splitlines() if x.strip()]
  if any(r.get('order')==ORDER and r.get('kind')=='price_difference' for r in old):return {'ok':False,'error':'already_recorded_check_receipt'}
  with httpx.Client(timeout=15,trust_env=False) as c:
   r=c.get(B+'chain');r.raise_for_status();wei=int(r.json()['credit_wei'])
   if wei<=0:return {'ok':False,'error':'wrong_chain'}
   to,err=payer(c,wei,p['at'])
  if err:return {'ok':False,'error':err}
  data='0x'+hashlib.sha256(('price_difference:'+ORDER).encode()).hexdigest()
  z=dict(order=ORDER,kind='price_difference',amount=AMOUNT,to=to,tx=PAY_TX,why='quoted 584,100 before paying 649,000')
  record(f,**z,state='sending',data=data)
  tx=k.pay(to_checksum_address(to),AMOUNT*wei,data,role='shop');record(f,**z,state='sent',refund=tx)
  return {'ok':True,**z,'refund':tx}
