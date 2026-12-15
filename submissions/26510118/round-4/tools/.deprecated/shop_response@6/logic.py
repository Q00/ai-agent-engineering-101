import asyncio,base64,fcntl,hashlib,json,os,re,time,uuid
from pathlib import Path
import httpx
D=Path('data');B='https://market.ourolabs.ai/api/';S=r'g[0-9a-f]{8}';HEAD={'alg':'EIP191','typ':'JWT'}
def load(n,d=None):
 try:return json.loads((D/(n+'.json')).read_text())
 except FileNotFoundError:
  if d is None:raise
  return d
def write(n,x,mode):
 with (D/n).open(mode) as f:f.write(json.dumps(x)+'\n');f.flush();os.fsync(f.fileno())
def save(n,x):
 write(n+'.tmp',x,'w');os.replace(D/(n+'.tmp'),D/(n+'.json'))
def add(n,**x):write(n+'.jsonl',x,'a')
def warn(s):add('journal',at=int(time.time()),kind='learning',text=s,facts={})
def out(s,end=False,j=None):
 y=dict(reply=s,state='completed' if end else 'input_required')
 if j:y['data']={'checkout_jwt':j}
 return y
def read(c,p,**kw):
 with c.stream('GET',B+p,**kw) as r:
  r.raise_for_status();b=bytearray()
  for w in r.iter_bytes():
   b.extend(w)
   if len(b)>4194304:raise ValueError()
 return json.loads(b)
def catalog(c,q):
 x=read(c,'catalog')
 if isinstance(x,dict):x=next((x[k] for k in ('items','catalog','skus','products') if k in x),x)
 if isinstance(x,dict):x=[dict(v,sku=v.get('sku',k)) for k,v in x.items() if isinstance(v,dict)]
 a=[u for u in x if str(u.get('sku',u.get('id',''))).casefold()==q]
 if len(a)>1 or not x:raise ValueError()
 return next(iter(a),None)
async def model(s,m):
 p=dict(purpose='parse',response_format={'type':'json_object'},messages=[dict(role='system',content='intent(ask/buy/haggle/problem/out_of_scope/chat), item(품목), budget(원 정수), refers_previous(bool) JSON 추출. 미상 null. 교체는 ask.'),dict(role='user',content=json.dumps([s,m],ensure_ascii=False))])
 async def get():
  async with httpx.AsyncClient(trust_env=False) as c:
   r=await c.post('http://127.0.0.1:9100/v1/chat/completions',json=p);r.raise_for_status()
   return json.loads(r.json()['choices'][0]['message']['content'])
 try:
  x=await asyncio.wait_for(get(),8);i,q,b,v=(x[k] for k in ('intent','item','budget','refers_previous'))
  if i in 'ask buy haggle problem out_of_scope chat'.split() and type(v)==bool and (q is None or isinstance(q,str) and len(q)<=80) and (b is None or type(b)==int and 0<b<=10**9):return i,q,b,v
 except Exception:pass
def fallback(s,r):
 q=next((w for w in r['words'] if w in s),'');b=re.search(r'(\d[\d,]{0,10})\s*(만)?\s*원',s)
 return ('haggle' if re.search(r['patterns']['haggle'],s) else 'ask',q,int(b[1].replace(',',''))*(10000 if b[2] else 1) if b else None,not q)
def reg(c,k):
 n=lambda s:s.rstrip('/').removesuffix('/.well-known/agent-card.json');a=k.address('shop').lower()
 if [u['pubkey'].lower() for u in read(c,'shops')['shops'] if n(u['url'])==n(k.shop_url)]!=[a]:raise ValueError()
 return a
def verify(j,p,a):
 try:
  from eth_account import Account
  from eth_account.messages import encode_defunct
  h,b,s=j.split('.');d=lambda x:base64.urlsafe_b64decode(x+'='*(-len(x)%4));v=json.loads(d(b))
  return json.loads(d(h))==HEAD and v==p and all(type(v[k]) is type(p[k]) for k in p) and Account.recover_message(encode_defunct(text=h+'.'+b),signature=d(s)).lower()==a
 except Exception:return False
def price(u,p,t,z,b):
 f,a=p['fixed'],p['adjustable'];r,c,at=(u[k] for k in ('list_price','cost','supplied_at'));up=lambda x,y:(x+y-1)//y
 if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return
 age=t-at;mid=age>=3600*a['first_markdown_hours'];pct=f['late_pct_of_retail'] if age>=3600*f['late_markdown_hours'] else f['first_markdown_pct_of_retail'] if mid else f['retail_cap_pct']
 floor=up(100*(1+c+f['fee_flat']+up(c*f['holding_bp_per_hour']*age,36000000)),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,0 if mid else up(r*a['haggle_pct'],100));hi=max(lo,r*pct//100);n=[hi,(hi+lo+1)//2,lo][z];n=min(n,b) if b and z else n
 if lo<=n<=min(b or r,r):return n
def label(u,n):return f'{u["name"]} / 현재 {u["grade"]}등급 / {n:,}원 / 72시간 보증 포함'
def issue(c,k,M,f,u,n,L,key,name,t):
 if (f['warranty_hours'],f['private_sales'])!=(72,True):raise ValueError()
 task=uuid.uuid4().hex;uid=u['unit'];p=dict(item=u['sku'],unit=uid,price=n,task=task,claim=u['grade'],warranty_hours=72,private=True)
 try:
  a=reg(c,k);j=next((j for j in (k.sign_jwt(p,'shop') for _ in range(2)) if verify(j,p,a)),None)
 except Exception:j=None
 if not j:warn('결제서 서명 검증 실패.');return out(M['jwt_error'])
 end=t+f['checkout_unknown_order_seconds'];L[uid]=dict(expires_at=end,checkout_id=task,key=key,name=name,p=p,j=j)
 add('checkouts',at=t,expires_at=end,id=task,unit=uid,sku=p['item'],price=n,digest=hashlib.sha256(j.encode()).hexdigest());save('checkout_locks',L)
 return out(label(u,n)+'\n'+M['invoice'],True,j)
def decide(c,k,r,p,m,L,t,x,codes,name,key,s,buy=False):
 M=r['msg'];i,q,b,_=x;h=lambda v:re.search(r['patterns'][v],s);pay=h('payment');yes=h('buy')
 topics={a:v for a,(pat,v) in r['faq'].items() if re.search(pat,s,re.I)}
 if re.search('입고|들어오|들어올',s) and not re.search('결제|배송|인도|받을',s):topics.pop('schedule',None)
 F=''.join(v+'\n' for v in topics.values())
 if re.search('이중.?입금',s) or '환불' in s and not ('warranty' in topics and re.search(r'고장\s*(?:나면|날 경우)',s)) or 'warranty' in topics and re.search(r'고장\s*났|작동하지\s*않',s):return {'defer':True}
 if F:
  pay=pay and re.search('결제서|서명|결제.{0,10}(?:실패|오류|못 했|안 돼)',s)
  if '?' in s:yes=next((y for v in re.findall(r'[^.?!\n]+[.?!]?',s) if not v.endswith('?') and (y:=re.search(r['patterns']['buy'],v))),None)
  M=dict(M,invoice=F+r['faq_invoice'],invoice_retry=F+r['faq_invoice'])
 buy=(buy or yes) and not h('negative') and ('?' not in s or F and yes)
 if len(codes)>1:return out(F+M['one'])
 code=next(iter(codes),'');scope=lambda u:u['kind']=='goods' and u['category'].startswith(tuple(r['categories']))
 if code:
  u=catalog(c,code)
  if not u:return out(F+M['unknown'],True)
  if not scope(u) or u['list_price']<p['adjustable']['inquiry_min_retail']:return out(F+M['scope'],True)
 elif h('scope'):return out(F+M['scope'],True)
 q=(q or '').strip().casefold();o=m.get('offer');o=o if o and (code==o if code else not q or q==m.get('item')) else None
 q=code or (o if o and (buy or pay or i=='haggle' or F) else q or m.get('item',''));b=b or (m.get('budget') if o else None)
 def ask():
  z=m.get('asked');m['asked']=True;return out((F if z else F+r['faq_item']).strip() if F else M['wait' if z else 'ask'])
 if i=='problem' and not (buy or pay or F):return {'defer':True}
 if not (q or pay or buy):return ask()
 d=read(c,'inventory',headers={'Authorization':'Bearer '+k.token('shop')});U={u['unit']:u for u in d['units']}
 if len(U)!=len(d['units']) or any(type(v['expires_at'])!=int or v['expires_at']<=0 for v in L.values()):raise ValueError()
 terms=re.findall(r'\d{1,4}\s*(?:l\b|리터|kg\b|인치)|퀸(?:사이즈)?|킹(?:사이즈)?',s) or (m.get('terms',[]) if o else []);norm=lambda s:re.sub(r'\s+|사이즈','',s.casefold()).replace('리터','l')
 def match(u):
  return scope(u) and (u.get('expires_at') or t+1)>t and (not q or q==u['sku'].casefold() or not code and q in u['name'].casefold()) and all(norm(v) in norm(u['name']) for v in terms)
 if buy or pay or F:
  A=[]
  for uid,l in L.items():
   u=U.get(uid);pp=l.get('p');j=l.get('j');live=t<l['expires_at'];same=l.get('key')==key and (buy or pay or live) or (buy or pay) and not F and name and name==l.get('name') and live
   if same and u and pp and j and match(u) and u['sku']==pp['item'] and u['grade']==pp['claim'] and (not b or pp['price']<=b):A.append((u,pp,j))
  if len(A)>1:return out(F+M['one'])
  if A:
   u,pp,j=A[0]
   if verify(j,pp,reg(c,k)):return out(label(u,pp['price'])+'\n'+M['invoice_retry' if pay else 'invoice'],True,j)
   warn('기존 결제서 검증 실패.');return out(F+M['jwt_error'])
 if pay:return out(F+M['problem'])
 if not q:return ask()
 z=min(2,m.get('step',0)+(i=='haggle')) if o and (buy or i=='haggle') else 0
 m.update(item=q,budget=b,step=z,terms=terms);A={}
 for u in U.values():
  if u['unit'] in L or u['grade'] not in ('A','B','C') or not match(u):continue
  n=price(u,p,t,z,b)
  if n:A.setdefault(u['sku'],(u,n))
 if not A:
  if F and o and not (buy or code):return out(F.strip())
  w=d['restock'];v='현재 열림(입고 미정)' if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));add('inquiries',at=t,item=q,budget=b,claimed_from=name);return out(F+M['unavailable'].format(window=v),True)
 u,n=next(iter(A.values()));m['offer']=u['sku'].casefold() if len(A)==1 else None
 if buy and len(A)==1 and (o or code or yes[0].strip('.! ') not in ('네','예')):return issue(c,k,M,p['fixed'],u,n,L,key,name,t)
 return out(F+'\n'.join(label(*v) for v in list(A.values())[:3]))
def run(a,k):
 try:
  r,p=load('talk_rules'),load('policy');s=str(a.get('text') or '')[:1500].casefold().strip();name=str(a.get('claimed_from') or '')[:100].strip();ctx=a.get('context_id') or a.get('task_id') or uuid.uuid4().hex;key=hashlib.sha256(repr((name,ctx)).encode()).hexdigest();d=a.get('data');d=d if isinstance(d,dict) else {};code=str(d.get('sku','')).casefold();codes=set(re.findall(r'(?<![a-z0-9])'+S+r'(?![a-z0-9])',s))
  if re.fullmatch(S,code):codes.add(code)
  m=load('talk_memory',{}).get(key,{});v=fallback(s,r);x=asyncio.run(model(s,m if time.time()-m.get('at',0)<1800 else {}))
  if not x:warn('모델 폴백.');x=v
  else:x=(x[0],v[1] or x[1],v[2] or x[2],x[3])
  with (D/'checkout_locks.lock').open('a') as g,httpx.Client(timeout=4,trust_env=False) as c:
   fcntl.flock(g,fcntl.LOCK_EX|fcntl.LOCK_NB);t=int(time.time());mem={v:w for v,w in load('talk_memory',{}).items() if t-w['at']<1800};m=mem.setdefault(key,{});m['at']=t;y=decide(c,k,r,p,m,load('checkout_locks',{}),t,x,codes,name,key,s,code in codes and d.get('action')=='buy');save('talk_memory',mem);return y
 except Exception:return out('지금은 재고를 확인할 수 없습니다. 잠시 뒤 다시 문의해 주세요.')
