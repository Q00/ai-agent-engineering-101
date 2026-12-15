import base64,fcntl,hashlib,json,math,os,re
from pathlib import Path
import httpx
D=Path('data'); B='https://market.ourolabs.ai/api/'; R='https://rpc-testnet.maroo.io'
H=r'0x[0-9a-f]{64}'; A=r'0x[0-9a-f]{40}'; O=r'o-[0-9a-f]{12}'; S=r'G[0-9a-f]{8}'
def norm(s):return s.rstrip('/').removesuffix('/.well-known/agent-card.json') if isinstance(s,str) else ''
SEED=('https://cultures-dozen-institutions-compensation.trycloudflare.com','https://track-executed-kodak-integrate.trycloudflare.com','https://lounge-remain-margaret-compact.trycloudflare.com')
JOIN=re.compile(r'\[market\] shop joined as .+? at (https://[^\s,]+)')
def ours(k):
 s={norm(k.shop_url),*SEED}
 for p in ('logs/agent-kit.log','logs/agent-kit.log.1'):
  try:s.update(norm(m) for m in JOIN.findall(Path(p).read_text(encoding='utf-8',errors='replace')))
  except OSError:pass
 s.discard('');return s
def digest(h):
 if not re.fullmatch('[0-9a-f]{64}',h):raise ValueError()
 return base64.urlsafe_b64encode(bytes.fromhex(h)).decode().rstrip('=')
def rows(f):return [json.loads(v) for v in f if v.strip()]
def customer(d,r,z,t,v,wei,mine):
 h=z['digest'];tx=d['tx_hash'];n=d['amount'];fee=d['shop_fee'];src=t['from'].lower();name=z['claimed_name'];item=d['name'];ts=r['ts']
 if not (isinstance(name,str) and 1<=len(name)<=100 and name==name.strip() and not re.search(r'[\x00-\x1f\x7f]',name) and isinstance(item,str) and 1<=len(item)<=250 and re.fullmatch(S,d['sku']) and re.fullmatch(O,d['order']) and re.fullmatch(H,tx) and re.fullmatch(A,src) and src!=mine and type(n) is int and n==z['price'] and type(fee) is int and 0<=fee<n and d['unit']==z['unit'] and d['sku']==z['sku'] and d['checkout_hash']==digest(h) and d['warranty_hours']==72 and type(ts) in (int,float) and math.isfinite(ts) and ts>=z['at']):raise ValueError()
 if not (t['hash'].lower()==tx and v['transactionHash'].lower()==tx and t['to'].lower()==mine and v['to'].lower()==mine and v['from'].lower()==src and v['blockHash'] and v['blockHash']==t['blockHash'] and int(v['status'],16)==1 and t['input'].lower()=='0x'+h and int(t['value'],16)==(n-fee)*wei):raise ValueError()
 return dict(order=d['order'],name=name,item=item,sku=d['sku'],price=n,at=ts,checkout_digest=h)
def append(f,row,sync=os.fsync):
 f.seek(0);old=rows(f)
 for r in old:
  if r['order']==row['order']:
   if r!=row:raise ValueError()
   return False
  if r['checkout_digest']==row['checkout_digest']:raise ValueError()
 f.seek(0,2);f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n');f.flush();sync(None if hasattr(f,'getvalue') else f.fileno());return True
def run(a,k):
 cur=a.get('after');lim=a.get('limit',4)
 if type(cur) is not int or cur<0 or type(lim) is not int or not 1<=lim<=8:return {'ok':False,'error':'invalid_args'}
 if k.testing:return {'ok':False,'error':'test_no_network'}
 added=skipped=0
 try:
  with httpx.Client(timeout=3.5,follow_redirects=False,trust_env=False) as c:
   def get(p,params=None,auth=False):
    q=c.get(B+p,params=params,headers={'Authorization':'Bearer '+k.token('shop')} if auth else {});q.raise_for_status();return q.json()
   def rpc(m,*p):
    q=c.post(R,json=dict(jsonrpc='2.0',id=1,method=m,params=p));q.raise_for_status();return q.json()['result']
   public=get('ledger',{'after':cur});own=ours(k);mine=k.address('shop').lower();wei=None;count=0;stopped=False;local=None
   for r in public:
    seq=r['seq'];pub=r['data']
    if type(seq) is not int or seq<=cur:raise ValueError()
    if r['kind']=='settle' and norm(pub.get('shop')) in own:
     if count==lim:stopped=True;break
     count+=1;o=pub['order']
     if not re.fullmatch(O,o):raise ValueError()
     with (D/'customers.jsonl').open('a+',encoding='utf-8') as f:
      fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB);f.seek(0);known=any(x['order']==o for x in rows(f))
     if not known:
      x=[v for v in get('ledger/sealed',{'order':o},True) if v['kind']=='settle']
      if len(x)!=1:raise ValueError()
      x=x[0];d=x['data']
      if d['order']!=o or norm(d['shop']) not in own or hashlib.sha256(x['salt'].encode()+k.canon(d)).hexdigest()!=x['sealed']:raise ValueError()
      if local is None:
       with (D/'checkouts.jsonl').open(encoding='utf-8') as f:local=rows(f)
      z=[v for v in local if digest(v['digest'])==d['checkout_hash']]
      if len(z)>1:raise ValueError()
      if not z or not z[0].get('claimed_name') or not d.get('tx_hash'):skipped+=1
      else:
       tx=d['tx_hash']
       if not re.fullmatch(H,tx):raise ValueError()
       if wei is None:
        ch=get('chain');wei=int(ch['credit_wei'])
        if ch['rpc']!=R or wei<=0 or int(rpc('eth_chainId'),16)!=ch['chain_id']:raise ValueError()
       row=customer(d,r,z[0],rpc('eth_getTransactionByHash',tx),rpc('eth_getTransactionReceipt',tx),wei,mine)
       with (D/'customers.jsonl').open('a+',encoding='utf-8') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);added+=append(f,row)
    cur=seq
  return dict(ok=True,next_after=cur,added=added,skipped_missing_proof=skipped,more=stopped or len(public)==500)
 except (OSError,httpx.HTTPError,KeyError,TypeError,ValueError,AttributeError):return dict(ok=False,next_after=cur,added=added,skipped_missing_proof=skipped,error='customer_sync_unverified')