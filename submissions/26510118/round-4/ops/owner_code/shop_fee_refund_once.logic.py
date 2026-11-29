import fcntl,hashlib,json,os,time
from pathlib import Path
import httpx
B='https://market.ourolabs.ai/api/';F=Path('data/refunds.jsonl')
ORDER='o-a55d4a1d30f0';TO='0x3d4cb31495b354fbc51eb7523f08443b091c9606';AMOUNT=3688
REFUND_TX='0xd3388d12503cc22fb703f86156ac3af27dc760139025d8b1e3dcbbc4a7b47d5e'
def rows():
 try:return [json.loads(x) for x in F.read_text().splitlines() if x.strip()]
 except FileNotFoundError:return []
def record(f,**x):
 f.seek(0,2);f.write(json.dumps(dict(at=time.time(),**x))+'\n');f.flush();os.fsync(f.fileno())
def run(a,k):
 if a!={'op':'pay','order':ORDER,'amount':AMOUNT}:return {'ok':False,'error':'bad_args','expected':{'op':'pay','order':ORDER,'amount':AMOUNT}}
 if getattr(k,'testing',False):return {'ok':False,'error':'writes_disabled_in_test'}
 from eth_utils import to_checksum_address
 with F.open('a+') as f:
  fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);f.seek(0);old=[json.loads(x) for x in f.read().splitlines() if x.strip()]
  if any(r.get('order')==ORDER and r.get('kind')=='fee_difference' for r in old):return {'ok':False,'error':'already_recorded_check_receipt'}
  if not any(r.get('order')==ORDER and r.get('state')=='sent' and r.get('refund')==REFUND_TX and r.get('to')==TO for r in old):return {'ok':False,'error':'original_refund_not_found'}
  with httpx.Client(timeout=15,trust_env=False) as c:
   r=c.get(B+'chain');r.raise_for_status();wei=int(r.json()['credit_wei'])
  if wei<=0:return {'ok':False,'error':'wrong_chain'}
  data='0x'+hashlib.sha256(('fee_difference:'+ORDER).encode()).hexdigest();z=dict(order=ORDER,kind='fee_difference',amount=AMOUNT,to=TO,original_refund=REFUND_TX)
  record(f,**z,state='sending',data=data)
  tx=k.pay(to_checksum_address(TO),AMOUNT*wei,data,role='shop');record(f,**z,state='sent',refund=tx)
  return {'ok':True,**z,'refund':tx}
