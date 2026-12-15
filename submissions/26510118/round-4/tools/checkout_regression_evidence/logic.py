from pathlib import Path
from datetime import datetime,timezone,timedelta
import base64,hashlib,json,re,math,httpx
CASES=(('13:06','박병우-277c'),('13:12','임명숙-a96b'),('13:24','이준영-a51d'),('13:38','황동준-65ea'),('14:21','김민영-7a21'),('14:59','이윤수-97d1'),('16:43','서재학-f3ca'),('17:07','윤태희-c1a2'))
KST=timezone(timedelta(hours=9)); B='https://market.ourolabs.ai/api/'; RPC='https://rpc-testnet.maroo.io'
TOKEN=re.compile(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{12,}|(?<![A-Za-z0-9])[A-Za-z0-9_+/=-]{48,}(?![A-Za-z0-9])')
HEX=re.compile(r'[a-f0-9]{64}');SKU=re.compile(r'G[0-9a-f]{8}',re.I);ADDR=re.compile(r'0x[0-9a-f]{40}'); ORDER=re.compile(r'o-[0-9a-f]{12}')
def epoch(hh):return int(datetime.fromisoformat('2026-11-28T'+hh).replace(tzinfo=KST).timestamp())
START=epoch('00:00');END=epoch('12:00')
def norm(s):return s.rstrip('/').removesuffix('/.well-known/agent-card.json') if isinstance(s,str) else ''
def clean(s,name):return TOKEN.sub('[가림]',s).replace(name,'[손님]')[:480]
def load(path):
 p=Path(path);rows=[];bad=0;cap=8*1024*1024
 if p.resolve()!=Path.cwd()/p or not p.is_file():return rows,{'available':False}
 with p.open('rb') as f:
  cut=f.seek(0,2)>cap;f.seek(-cap,2) if cut else f.seek(0)
  if cut:f.readline()
  for line in f.read(cap).splitlines():
   try:
    v=json.loads(line)
    if not isinstance(v,dict):raise ValueError()
    rows.append(v)
   except (ValueError,UnicodeError):bad+=1
 return rows,{'available':True,'tail_only':cut,'malformed':bad}
def turns(talk,a,b,n):
 r=[]
 for x in talk:
  t=x.get('ts')
  if x.get('from')==n and type(t) in (int,float) and a<=t<b and all(isinstance(x.get(k),str) for k in ('text','reply')):r.append({'at':int(t),'text':clean(x['text'],n),'reply':clean(x['reply'],n)})
 return sorted(r,key=lambda x:x['at'])
def select(talk,issued,at,name,offset):
 selected=turns(talk,at-1800,at+960,name);signals=[]
 for x in issued:
  t=x.get('at');s=x.get('sku')
  if type(t) is int and at-120<=t<at+180 and isinstance(s,str) and SKU.fullmatch(s):signals.append({'at':t,'sku':s})
 signals.sort(key=lambda x:x['at']);end=offset+3
 return {'turns':selected[offset:end],'turn_count':len(selected),'next_offset':end if end<len(selected) else None,'nearby_unlinked_issue_signals':signals[:10],'settlement_verified':False}
def morning(talk,issued,customers,offset):
 index={};seen={};found=[];unmatched=0
 for x in issued:
  h=x.get('digest')
  if isinstance(h,str) and HEX.fullmatch(h):index.setdefault(h,[]).append(x)
 for c in customers:
  h=c.get('checkout_digest')
  if isinstance(h,str) and HEX.fullmatch(h):seen[h]=seen.get(h,0)+1
 for c in customers:
  ct=c.get('at');h=c.get('checkout_digest');name=c.get('name');s=c.get('sku');price=c.get('price')
  if type(ct) not in (int,float) or not START<=ct<END or not isinstance(h,str) or not HEX.fullmatch(h):continue
  z=index.get(h,[])
  if seen[h]!=1 or len(z)!=1 or not isinstance(name,str) or not name or not isinstance(s,str) or not SKU.fullmatch(s) or type(price) is not int or price<=0:
   unmatched+=1;continue
  z=z[0];at=z.get('at')
  if type(at) is not int or not START<=at<=ct or z.get('sku')!=s or z.get('price')!=price or z.get('claimed_name')!=name:
   unmatched+=1;continue
  ts=turns(talk,at-1800,min(ct+90,at+1800),name);near=sorted(ts,key=lambda t:(abs(t['at']-at),t['at']))[:4]
  found.append({'issued_at':at,'settled_at':int(ct),'sku':s,'price':price,'message_candidates':sorted(near,key=lambda t:t['at']),'message_candidate_count':len(ts)})
 found.sort(key=lambda x:(not bool(x['message_candidates']),x['issued_at'],x['sku']));n=offset+1
 return {'matches':found[offset:n],'matched_count':len(found),'unmatched_customer_rows':unmatched,'next_offset':n if n<len(found) else None,'issue_settlement_link':'verified_customer_ledger_digest','talk_link':'unverified_name_and_time_only'}
def page(rows,after,own):
 if not isinstance(rows,list) or len(rows)>500:raise ValueError()
 cur=after;candidates=[];times=[]
 for row in rows:
  t=row['ts'];seq=row['seq'];d=row['data']
  if type(seq) is not int or seq<=cur or type(t) not in (float,int) or not math.isfinite(t):raise ValueError()
  cur=seq;times.append(t)
  if START<=t<END and row['kind']=='settle' and norm(d.get('shop'))==own and isinstance(d.get('sealed'),str) and HEX.fullmatch(d['sealed']):candidates.append({'seq':seq,'at':int(t)})
 return {'ok':True,'next_after':cur,'rows':len(rows),'min_at':int(min(times)) if times else None,'max_at':int(max(times)) if times else None,'candidates':candidates,'public_candidates_only':True}
def sealed(r,x,own,issued,k):
 t=r['ts'];q=r['data'];d=x['data'];h=x['sealed'];dg=d['checkout_hash']
 if not (type(t) in (int,float) and START<=t<END and r['kind']==x['kind']=='settle' and r['seq']==x['seq'] and ORDER.fullmatch(q['order']) and d['order']==q['order'] and norm(q['shop'])==norm(d['shop'])==own and h==q['sealed']==hashlib.sha256(x['salt'].encode()+k.canon(d)).hexdigest() and re.fullmatch('[A-Za-z0-9_-]{43}',dg)):raise ValueError()
 raw=base64.urlsafe_b64decode(dg+'=');hh=raw.hex()
 if base64.urlsafe_b64encode(raw).decode().rstrip('=')!=dg:raise ValueError()
 z=[v for v in issued if v.get('digest')==hh];n=d['amount'];f=d['shop_fee'];sku=d['sku'];tx=d['tx_hash']
 if not (len(z)==1 and type(z[0].get('at')) is int and START<=z[0]['at']<=t and SKU.fullmatch(sku) and z[0].get('sku')==sku and isinstance(d['unit'],str) and d['unit'] and z[0].get('unit')==d['unit'] and type(n) is int and type(z[0].get('price')) is int and n==z[0]['price'] and type(f) is int and 0<=f<n and d['warranty_hours']==72 and re.fullmatch(r'0x[0-9a-f]{64}',tx)):raise ValueError()
 return {'seq':r['seq'],'issued_at':z[0]['at'],'settled_at':int(t),'sku':sku,'price':n,'talk_link':'not_established'},hh,tx,n-f
def transfer(t,v,hh,tx,net,wei,mine):
 src=t['from'].lower();bh=t['blockHash']
 if not (ADDR.fullmatch(src) and src!=mine and t['hash'].lower()==v['transactionHash'].lower()==tx and t['to'].lower()==v['to'].lower()==mine and v['from'].lower()==src and isinstance(bh,str) and re.fullmatch(r'0x[0-9a-fA-F]{64}',bh) and bh==v['blockHash'] and int(v['status'],16)==1 and t['input'].lower()=='0x'+hh and int(t['value'],16)==net*wei):raise ValueError()
def remote(a,k,op):
 key='after' if op=='morning_page' else 'seq';n=a.get(key)
 if set(a)!={'op',key} or type(n) is not int or n<(0 if key=='after' else 1):raise ValueError('invalid args')
 if k.testing:return {'ok':False,'error':'test_no_network'}
 try:
  own=norm(k.shop_url)
  if not own:raise ValueError()
  with httpx.Client(timeout=3.5,follow_redirects=False,trust_env=False) as c:
   def get(p,params=None,auth=False):
    q=c.get(B+p,params=params,headers={'Authorization':'Bearer '+k.token('shop')} if auth else {});q.raise_for_status();return q.json()
   def rpc(m,*p):
    q=c.post(RPC,json={'jsonrpc':'2.0','id':1,'method':m,'params':p});q.raise_for_status();return q.json()['result']
   rows=get('ledger',{'after':n if key=='after' else n-1})
   if key=='after':return page(rows,n,own)
   r=rows[0]
   if r['seq']!=n or r['kind']!='settle' or norm(r['data'].get('shop'))!=own or not START<=r['ts']<END or not HEX.fullmatch(r['data']['sealed']):raise ValueError()
   x,=get('ledger/sealed',{'seq':n},True);issued,cov=load('data/checkouts.jsonl')
   proof,hh,tx,net=sealed(r,x,own,issued,k)
   ch=get('chain');wei=int(ch['credit_wei']);mine=k.address('shop').lower()
   if wei<=0 or ch['rpc']!=RPC or int(rpc('eth_chainId'),16)!=ch['chain_id'] or not ADDR.fullmatch(mine):raise ValueError()
   transfer(rpc('eth_getTransactionByHash',tx),rpc('eth_getTransactionReceipt',tx),hh,tx,net,wei,mine)
   return {'ok':True,'verified':True,'coverage':cov,**proof}
 except (ValueError,KeyError,TypeError,IndexError,AttributeError,OSError,httpx.HTTPError):return {'ok':False,'error':'unverified','verified':False}
def run(a,k):
 op=a.get('op')
 if op in ('morning_page','prove_morning'):return remote(a,k,op)
 o=a.get('offset',0);am=op=='morning_success';i=a.get('case')
 if type(o) is not int or o<0 or (set(a)-{'op','offset'} if am else set(a)-{'case','offset'} or type(i) is not int or not 1<=i<=8):raise ValueError('invalid args')
 r,rm=load('logs/talk.jsonl');c,cm=load('data/checkouts.jsonl');coverage={'talk':rm,'issued':cm}
 if am:
  p,pm=load('data/customers.jsonl');coverage['customer_ledger']=pm
  return {'coverage':coverage,**morning(r,c,p,o)}
 when,n=CASES[i-1];return {'case':i,'time_kst':when,'coverage':coverage,**select(r,c,epoch(when),n,o)}