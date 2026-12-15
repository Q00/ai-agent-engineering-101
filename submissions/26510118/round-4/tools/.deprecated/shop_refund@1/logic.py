import base64,fcntl,hashlib,json,os,re,time
from pathlib import Path
import httpx
D=Path('data');B='https://market.ourolabs.ai/api/';R='https://rpc-testnet.maroo.io';CAP=1500000
H=r'0x[0-9a-f]{64}';A=r'0x[0-9a-f]{40}'
def ok(**x):return dict(ok=True,**x)
def no(e):return dict(ok=False,error=e)
def rows(p):return [json.loads(x) for x in (D/p).read_text().splitlines()]
def policy():return json.loads((D/'policy.json').read_text())['fixed']
def record(f,**x):
 f.seek(0,2);f.write(json.dumps(dict(at=time.time(),**x))+'\n');f.flush();os.fsync(f.fileno())
def work(a,k,c,f=None):
 def get(path,h=None,**p):
  r=c.get(B+path,headers=h,params=p);r.raise_for_status();return r.json()
 def rpc(method,*p):
  r=c.post(R,json=dict(jsonrpc='2.0',id=1,method=method,params=p));r.raise_for_status();return r.json()['result']
 op=a.get('op','scan');s=k.shop_url.rstrip('/').removesuffix('/.well-known/agent-card.json');urls={s,s+'/.well-known/agent-card.json'}
 order=a.get('order','');after=a.get('after',-500)
 if op=='scan':
  if type(after)!=int or after< -500:return no('bad_cursor')
  q=get('ledger',after=after);return ok(orders=[r['data']['order'] for r in q if r['kind']=='broken' and r['data'].get('shop','').rstrip('/') in urls],next_after=q[-1]['seq'] if q else after)
 if op not in ('inspect','pay','unsettled'):return no('bad_op')
 ch=get('chain');wei=int(ch['credit_wei']);mine=k.address('shop').lower();p=policy()
 if ch['rpc']!=R or int(rpc('eth_chainId'),16)!=ch['chain_id'] or wei<=0:return no('wrong_chain')
 if op=='unsettled':tx=a.get('tx','').lower()
 else:
  if not isinstance(order,str) or not re.fullmatch(r'[\w-]{1,100}',order):return no('bad_order')
  m={}
  for r in get('ledger/sealed',{'Authorization':'Bearer '+k.token('shop')},order=order):
   d,j=r['data'],r['kind']
   if j in m or d['order']!=order or d['shop'].rstrip('/') not in urls or hashlib.sha256(r['salt'].encode()+k.canon(d)).hexdigest()!=r['sealed']:return no('invalid_seal')
   m[j]=d
  if 'settle' not in m or 'broken' not in m:return no('no_warranty_event')
  x,y=m['settle'],m['broken'];w=x['warranty_hours']
  if y['unit']!=x['unit'] or y['buyer']!=x['buyer'] or y['warranty_hours']!=w or not 0<=y['hours_after_sale']<=w<=p['warranty_hours'] or y['refunded']!=0:return no('not_refundable')
  tx=x['tx_hash'].lower()
 if not re.fullmatch(H,tx):return no('bad_hash')
 t=rpc('eth_getTransactionByHash',tx);r=rpc('eth_getTransactionReceipt',tx)
 if not t or not r:return no('unconfirmed')
 src=t['from'].lower();v=int(t['value'],16);h=t['input'].lower()
 if t['hash'].lower()!=tx or r['transactionHash'].lower()!=tx or t['to'].lower()!=mine or r['to'].lower()!=mine or r['from'].lower()!=src or src==mine or not re.fullmatch(A,src) or not re.fullmatch(H,h) or int(r['status'],16)!=1 or not r['blockHash'] or t['blockHash']!=r['blockHash'] or v<=0 or v%wei:return no('invalid_transfer')
 if op=='unsettled':
  q=[z for z in rows('checkouts.jsonl') if '0x'+z['digest']==h]
  if len(q)!=1:return no('unmatched_checkout')
  z=q[0];n=z['price']
  if v!=(n-n*p['fee_pct']//100-p['fee_flat'])*wei:return no('amount_mismatch')
  return ok(tx=tx,checkout=z['id'],amount=v//wei,state='needs_order_and_final_nonsettlement_check')
 b=x['checkout_hash'];digest='0x'+base64.urlsafe_b64decode(b+'='*(-len(b)%4)).hex()
 if h!=digest or v!=(x['amount']-x['shop_fee'])*wei:return no('amount_or_checkout_mismatch')
 z=dict(order=order,tx=tx,amount=v//wei,to=src)
 if op=='inspect':return ok(**z)
 f.seek(0)
 if any(d['order']==order or d['tx']==tx for d in map(json.loads,f)):return no('already_recorded_check_receipt')
 if v>CAP*wei or int(rpc('eth_getBalance',mine,'pending'),16)<v+(p['minimum_cash']+ch['network_fee_credits'])*wei:return no('payment_cap_or_cash_floor')
 data='0x'+hashlib.sha256(('refund:'+tx).encode()).hexdigest();record(f,**z,state='sending',data=data)
 refund=k.pay(src,v,data,role='shop');record(f,**z,state='sent',refund=refund)
 return ok(**z,refund=refund)
def run(a,k):
 try:
  with httpx.Client(timeout=8,trust_env=False) as c:
   if a.get('op')!='pay':return work(a,k,c)
   with (D/'refunds.jsonl').open('a+') as f:
    fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);return work(a,k,c,f)
 except Exception as e:return no(type(e).__name__)