import fcntl,hashlib,json,os,time
from pathlib import Path
import httpx
B='https://market.ourolabs.ai/api/';F=Path('data/refunds.jsonl');C=Path('data/customers.jsonl')
# Warranty refunds before shop_refund v5 returned what the shop received (price minus the 1% + 210 sale fee).
# The owner's call (12/1 19:00): send each customer the rest of the price, once.
DUE={'o-7a404a2eb6bb':dict(name='김현정-c76c',price=346500,refunded=342825,to='0xc3e6f07e444f719b9e669ce909ae63c776df04f3',
                          refund_tx='0x8aedd21ace762899fcbaa38a4aca8e2d5e7edc5a661ea7beb35f6c8bc1025bab'),
     'o-dcc07ebc4419':dict(name='주성진-7878',price=96669,refunded=95493,to='0x51fea1a5bf9f55cb3e0db78ad77b9033735b6596',
                          refund_tx='0x9508ed12979ec6982a1347ec8d02520093fdd11032736028d15307ab130862d3')}
def due(o):return DUE[o]['price']-DUE[o]['refunded']
def record(f,**x):
 f.seek(0,2);f.write(json.dumps(dict(at=time.time(),**x),ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
def paid_ok(o):
 try:rs=[json.loads(x) for x in C.read_text(encoding='utf-8').splitlines() if x.strip()]
 except FileNotFoundError:return False
 d=DUE[o];return any(r.get('order')==o and r.get('name')==d['name'] and r.get('price')==d['price'] for r in rs)
def run(a,k):
 o=a.get('order')
 if o not in DUE or a!={'op':'pay','order':o,'amount':due(o)}:
  return {'ok':False,'error':'bad_args','expected':[{'op':'pay','order':x,'amount':due(x)} for x in DUE]}
 if getattr(k,'testing',False):return {'ok':False,'error':'writes_disabled_in_test'}
 from eth_utils import to_checksum_address
 d=DUE[o]
 if not paid_ok(o):return {'ok':False,'error':'paid_row_not_found'}
 with F.open('a+') as f:
  fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);f.seek(0);old=[json.loads(x) for x in f.read().splitlines() if x.strip()]
  if any(r.get('order')==o and r.get('kind')=='fee_difference' for r in old):return {'ok':False,'error':'already_recorded_check_receipt'}
  if not any(r.get('order')==o and r.get('state')=='sent' and not r.get('kind') and r.get('refund')==d['refund_tx'] and r.get('to')==d['to'] and r.get('amount')==d['refunded'] for r in old):
   return {'ok':False,'error':'original_refund_not_found'}
  with httpx.Client(timeout=15,trust_env=False) as c:
   r=c.get(B+'chain');r.raise_for_status();wei=int(r.json()['credit_wei'])
  if wei<=0:return {'ok':False,'error':'wrong_chain'}
  data='0x'+hashlib.sha256(('fee_difference:'+o).encode()).hexdigest()
  z=dict(order=o,kind='fee_difference',amount=due(o),to=d['to'],original_refund=d['refund_tx'])
  record(f,**z,state='sending',data=data)
  tx=k.pay(to_checksum_address(d['to']),due(o)*wei,data,role='shop');record(f,**z,state='sent',refund=tx)
  return {'ok':True,**z,'refund':tx}
