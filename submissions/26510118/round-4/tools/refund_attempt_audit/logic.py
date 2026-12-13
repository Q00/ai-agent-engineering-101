import hashlib,json,re,time
from pathlib import Path
import httpx
R='https://rpc-testnet.maroo.io'; C='https://market.ourolabs.ai/api/chain'
def payload(tx):return '0x'+hashlib.sha256(('refund:'+tx).encode()).hexdigest()
def local(o,t,p=Path('data/refunds.jsonl')):
 try:
  with p.open() as f:
   out=[]
   for line in f:
    x=json.loads(line)
    if x.get('order')==o or x.get('tx')==t:out.append(dict(state=x.get('state'),refund=x.get('refund')))
   return dict(status='read',matches=out)
 except FileNotFoundError:return dict(status='missing')
 except (OSError,ValueError,AttributeError) as e:return dict(status=type(e).__name__)
def audit(a,m,c,now):
 o,t,y,v,s=(a.get(k) for k in ('order','tx','to','amount','since'))
 if any(not isinstance(x,str) or not re.fullmatch(p,x) for x,p in [(o,r'o-[0-9a-f]{12}'),(t,r'0x[0-9a-f]{64}'),(y,r'0x[0-9a-f]{40}')]) or type(v)!=int or not 0<v<=1500000 or type(s)!=int or not now-86400<=s<=now:return dict(ok=False,error='bad_args')
 out=dict(local=local(o,t))
 def rpc(method,*params):
  r=c.post(R,json=dict(jsonrpc='2.0',id=1,method=method,params=params));r.raise_for_status();return r.json()['result']
 def block(n,full=False):
  b=rpc('eth_getBlockByNumber',hex(n),full)
  if not b or int(b['number'],16)!=n:raise ValueError('missing_block')
  return b
 try:
  r=c.get(C);r.raise_for_status();ch=r.json();w=int(ch['credit_wei'])
  if ch['rpc']!=R or w<=0 or int(rpc('eth_chainId'),16)!=ch['chain_id']:return dict(out,ok=False,error='chain')
  tip=int(rpc('eth_blockNumber'),16);start=a.get('block')
  if start is None:
   lo,hi=0,tip
   while lo<hi:
    mid=(lo+hi)//2
    if int(block(mid)['timestamp'],16)<s:lo=mid+1
    else:hi=mid
   start=max(0,lo-1)
  if type(start)!=int or not 0<=start<=tip+1:return dict(out,ok=False,error='bad_block')
  end=min(tip+1,start+32);matches=[];data=payload(t)
  for n in range(start,end):
   b=block(n,True)
   for x in b['transactions']:
    if x['from'].lower()!=m or x.get('input','').lower()!=data:continue
    h=x['hash'];rr=rpc('eth_getTransactionReceipt',h)
    exact=(x.get('to') or '').lower()==y and int(x['value'],16)==v*w
    verified=bool(rr and rr['transactionHash']==h and rr['blockHash']==b['hash'] and rr['from'].lower()==m and (rr['to'] or '').lower()==y)
    matches.append(dict(hash=h,block=n,exact=exact,status=int(rr['status'],16) if verified else None))
  return dict(out,ok=True,from_block=start,next_block=end,tip=tip,more=end<=tip,matches=matches,absence_proves_no_payment=False)
 except (OSError,ValueError,TypeError,AttributeError,KeyError,httpx.HTTPError) as e:return dict(out,ok=False,error=type(e).__name__)
def run(a,k):
 with httpx.Client(timeout=4,trust_env=False) as c:return audit(a,k.address('shop').lower(),c,time.time())