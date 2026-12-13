import base64,fcntl,hashlib,json,os,re,time
from pathlib import Path
import httpx
D=Path('data');B='https://market.ourolabs.ai/api/';R='https://rpc-testnet.maroo.io';CAP=1500000
H=r'0x[0-9a-f]{64}';A=r'0x[0-9a-f]{40}';O=r'[\w-]{1,100}'
RECOVERY=dict(order='o-a55d4a1d30f0',tx='0x4a9fec163954d82a0aea32c0db1b2196e3cc79b8b760a0052a2a35a3cbc09290',amount=344162,to='0x3d4cb31495b354fbc51eb7523f08443b091c9606')
PAY_OPS=('pay','pay_unsettled','retry_owner_confirmed')
def ok(**x):return dict(ok=True,**x)
def no(e,**x):return dict(ok=False,error=e,**x)
def rows(p):
 try:return [json.loads(x) for x in (D/p).read_text().splitlines()]
 except FileNotFoundError:return []
def policy():return json.loads((D/'policy.json').read_text())['fixed']
def record(f,**x):
 f.seek(0,2);f.write(json.dumps(dict(at=time.time(),**x))+'\n');f.flush();os.fsync(f.fileno())
def digest(s):return '0x'+base64.urlsafe_b64decode(s+'='*(-len(s)%4)).hex()
def checksum(src):
 from eth_utils import to_checksum_address
 return to_checksum_address(src)
def payout(k,f,z,v,data,recover=False):
 f.seek(0);matches=[d for d in map(json.loads,f) if d.get('tx')==z['tx'] or ('order' in z and d.get('order')==z['order'])]
 if recover:
  if z!=RECOVERY or len(matches)!=1:return no('recovery_record_mismatch')
  m=matches[0]
  if m.get('state')!='sending' or m.get('refund') or m.get('data')!=data or any(m.get(key)!=value for key,value in z.items()):return no('recovery_record_mismatch')
 elif matches:return no('already_recorded_check_receipt')
 dest=checksum(z['to'])
 if recover:record(f,**z,state='not_sent_owner_confirmed',data=data,reason='lowercase_address_rejected_before_signing')
 record(f,**z,state='sending',data=data)
 refund=k.pay(dest,v,data,role='shop');record(f,**z,state='sent',refund=refund)
 return ok(**z,refund=refund)
def work(a,k,c,f=None):
 def get(path,h=None,**p):
  r=c.get(B+path,headers=h,params=p);r.raise_for_status();return r.json()
 def rpc(method,*p):
  r=c.post(R,json=dict(jsonrpc='2.0',id=1,method=method,params=p));r.raise_for_status();return r.json()['result']
 op=a.get('op','scan');s=k.shop_url.rstrip('/').removesuffix('/.well-known/agent-card.json');urls={s,s+'/.well-known/agent-card.json'}
 def auth():return {'Authorization':'Bearer '+k.token('shop')}
 def sealed(order):
  if not isinstance(order,str) or not re.fullmatch(O,order):raise ValueError('bad_order')
  m={}
  for r in get('ledger/sealed',auth(),order=order):
   d,j=r['data'],r['kind']
   if j in m or d['order']!=order or d['shop'].rstrip('/') not in urls or hashlib.sha256(r['salt'].encode()+k.canon(d)).hexdigest()!=r['sealed']:raise ValueError('invalid_seal')
   m[j]=d
  return m
 after=a.get('after',-500)
 if op=='scan':
  if type(after)!=int or after< -500:return no('bad_cursor')
  q=get('ledger',after=after)
  return ok(orders=[r['data']['order'] for r in q if r['kind']=='broken' and r['data'].get('shop','').rstrip('/') in urls],settled_orders=[r['data']['order'] for r in q if r['kind']=='settle' and r['data'].get('shop','').rstrip('/') in urls],next_after=q[-1]['seq'] if q else after,more=len(q)==500)
 if op not in ('inspect','inbound','unsettled',*PAY_OPS):return no('bad_op')
 recover=op=='retry_owner_confirmed'
 if recover and a.get('order')!=RECOVERY['order']:return no('recovery_order_mismatch')
 ch=get('chain');wei=int(ch['credit_wei']);mine=k.address('shop').lower();p=policy()
 if ch['rpc']!=R or int(rpc('eth_chainId'),16)!=ch['chain_id'] or wei<=0:return no('wrong_chain')
 def transfer(tx):
  if not re.fullmatch(H,tx):raise ValueError('bad_hash')
  t=rpc('eth_getTransactionByHash',tx);r=rpc('eth_getTransactionReceipt',tx)
  if not t or not r:raise ValueError('unconfirmed')
  src=t['from'].lower();v=int(t['value'],16);h=t['input'].lower()
  if t['hash'].lower()!=tx or r['transactionHash'].lower()!=tx or (t['to'] or '').lower()!=mine or (r['to'] or '').lower()!=mine or r['from'].lower()!=src or src==mine or not re.fullmatch(A,src) or not re.fullmatch(H,h) or int(r['status'],16)!=1 or not r['blockHash'] or t['blockHash']!=r['blockHash'] or v<=0 or v%wei:raise ValueError('invalid_transfer')
  return src,v,h
 if op=='inbound':
  lim=a.get('limit',5);latest=int(rpc('eth_blockNumber'),16)-1;block=a.get('block',max(0,latest-lim+1) if type(lim)==int else None)
  if type(lim)!=int or not 1<=lim<=8 or type(block)!=int or block<0:return no('bad_block_range')
  hashes={'0x'+z['digest']:z['id'] for z in rows('checkouts.jsonl')};out=[];stop=min(block+lim,latest+1)
  if not hashes:return ok(candidates=[],next_block=max(block,stop),through=latest)
  for n in range(block,stop):
   b=rpc('eth_getBlockByNumber',hex(n),True)
   if b is None:return no('missing_block',block=n)
   for t in b['transactions']:
    h=t.get('input','').lower()
    if (t.get('to') or '').lower()==mine and h in hashes:out.append(dict(tx=t['hash'],checkout=hashes[h],block=n))
  return ok(candidates=out,next_block=max(block,stop),through=latest)
 if op in ('unsettled','pay_unsettled'):
  tx=str(a.get('tx','')).lower();src,v,h=transfer(tx)
  q=[z for z in rows('checkouts.jsonl') if '0x'+z['digest']==h]
  if len(q)!=1:return no('unmatched_checkout')
  z=q[0];n=z['price']
  if v!=(n-n*p['fee_pct']//100-p['fee_flat'])*wei:return no('amount_mismatch')
  y=dict(tx=tx,checkout=z['id'],unit=z['unit'],amount=v//wei)
  i=get('inventory',auth())
  if any(u['unit']==z['unit'] for u in i['units']):return ok(**y,state='hold_unit_in_stock')
  proof=a.get('proof_order')
  if not proof:return ok(**y,state='hold_need_sealed_settlement')
  x=sealed(proof).get('settle')
  if not x or x.get('unit')!=z['unit'] or x.get('sku')!=z['sku']:return no('wrong_settled_unit')
  stx=x['tx_hash'].lower()
  if stx==tx:return ok(**y,state='already_settled_no_unsettled_refund')
  other,paid,sh=transfer(stx)
  if other==src or sh!=digest(x['checkout_hash']) or paid!=(x['amount']-x['shop_fee'])*wei:return no('not_proven_other_buyer')
  z=dict(**y,proof_order=proof,to=src)
  if op=='unsettled':return ok(**z,state='eligible')
 else:
  order=a.get('order','');m=sealed(order)
  if 'settle' not in m or 'broken' not in m:return no('no_warranty_event')
  x,y=m['settle'],m['broken'];w=x['warranty_hours']
  if y['unit']!=x['unit'] or y['buyer']!=x['buyer'] or y['warranty_hours']!=w or not 0<=y['hours_after_sale']<=w<=p['warranty_hours'] or y['refunded']!=0:return no('not_refundable')
  tx=x['tx_hash'].lower();src,v,h=transfer(tx)
  if h!=digest(x['checkout_hash']) or v!=(x['amount']-x['shop_fee'])*wei:return no('amount_or_checkout_mismatch')
  z=dict(order=order,tx=tx,amount=v//wei,to=src)
  if op=='inspect':return ok(**z)
  if recover and (z!=RECOVERY or not h.startswith('0xce4d1e02')):return no('recovery_original_mismatch')
 if v>CAP*wei or int(rpc('eth_getBalance',mine,'pending'),16)<v+(p['minimum_cash']+ch['network_fee_credits'])*wei:return no('payment_cap_or_cash_floor')
 data='0x'+hashlib.sha256(('refund:'+tx).encode()).hexdigest()
 return payout(k,f,z,v,data,recover)
def run(a,k):
 try:
  with httpx.Client(timeout=7,trust_env=False) as c:
   if a.get('op') not in PAY_OPS:return work(a,k,c)
   with (D/'refunds.jsonl').open('a+') as f:
    fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);return work(a,k,c,f)
 except ValueError as e:return no(str(e) if str(e) in ('bad_order','invalid_seal','bad_hash','unconfirmed','invalid_transfer') else 'ValueError')
 except Exception as e:return no(type(e).__name__)
