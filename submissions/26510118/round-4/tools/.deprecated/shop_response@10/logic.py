import asyncio,base64,fcntl,hashlib,json,os,re,time,uuid
from pathlib import Path
import httpx
D=Path('data');B='https://market.ourolabs.ai/api/';S=r'g[0-9a-f]{8}'
NO=r'제습기|세탁기|휴대\s*(?:전화|폰)|스마트폰|핸드폰|노트북'
PAID=r'(?:돈|금액|대금|토큰)(?:을|를|은)?\s*(?:이미\s*)?(?:보냈|보낸|냈)|(?:결제|송금|입금|이체)(?:를|은)?\s*(?:이미\s*)?(?:했|완료|드렸|됐|한\s*상태)|이중.?입금|중복.{0,4}(?:입금|결제)'
SHOP_REPLY='제안 감사합니다. 주인에게 전달하고 답을 드리겠습니다.'
def load(n,d=None):
 try:return json.loads((D/(n+'.json')).read_text())
 except FileNotFoundError:
  if d is None:raise
  return d
def write(n,x,mode):
 with (D/n).open(mode) as f:f.write(json.dumps(x)+'\n');f.flush();os.fsync(f.fileno())
def save(n,x):write(n+'.tmp',x,'w');os.replace(D/(n+'.tmp'),D/(n+'.json'))
def add(n,**x):write(n+'.jsonl',x,'a')
def log(r,k,**facts):add('journal',at=int(time.time()),kind='learning',text=r['msg'][k],facts=facts)
def out(s,end=False,j=None):
 y=dict(reply=s.strip(),state='completed' if end else 'input_required')
 if j:y['data']={'checkout_jwt':j}
 return y
def read(c,p,**kw):
 with c.stream('GET',B+p,**kw) as r:
  r.raise_for_status();b=bytearray()
  for w in r.iter_bytes():
   b.extend(w)
   if len(b)>4194304:raise ValueError()
 return json.loads(b)
def inbox_rows():
 try:
  with (D/'shop_inbox.jsonl').open() as f:
   for line in f:yield json.loads(line)
 except FileNotFoundError:return

def inbox_op(a):
 try:
  with (D/'shop_inbox.lock').open('a') as f:
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
   pending={};done=set()
   for row in inbox_rows():
    i=row['id']
    if row['kind']=='notified':done.add(i);pending.pop(i,None)
    elif i not in done:pending.setdefault(i,row)
   if a['op']=='shop_inbox':return dict(ok=True,pending=len(pending),message=next(iter(pending.values()),None))
   i=a['id']
   if i in done:return dict(ok=True,already_notified=True)
   if i not in pending:return dict(ok=False,error='unknown_record')
   add('shop_inbox',kind='notified',id=i,at=int(time.time()));return dict(ok=True)
 except Exception:return dict(ok=False,error='shop_inbox_unavailable')

def shop_intake(a):
 name=a.get('claimed_from')
 if not isinstance(name,str) or not name:return None
 try:
  with httpx.Client(timeout=4,trust_env=False) as c:shops=read(c,'shops')['shops']
  if not isinstance(shops,list) or any(not isinstance(row.get('name'),str) for row in shops):raise ValueError()
  if not any(row['name']==name for row in shops):return None
  t=int(time.time());text=a.get('text');raw=a.get('data');norm=' '.join(text.split()).casefold() if isinstance(text,str) else ''
  date=time.strftime('%Y-%m-%d',time.gmtime(t+32400));key=hashlib.sha256(json.dumps([date,name,norm or raw],sort_keys=True).encode()).hexdigest()
  with (D/'shop_inbox.lock').open('a') as f:
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
   add('shop_inbox',kind='received',id=key,at=t,claimed_from=name,verified=False,text=text,data=raw)
  return out(SHOP_REPLY,True)
 except Exception:return {'defer':True}

def catalog(c,q):
 x=read(c,'catalog')
 if isinstance(x,dict):x=next((x[k] for k in ('items','catalog','skus','products') if k in x),x)
 if isinstance(x,dict):x=[dict(v,sku=v.get('sku',k)) for k,v in x.items()]
 a=[u for u in x if str(u.get('sku',u.get('id',''))).casefold()==q]
 if len(a)>1 or not x:raise ValueError()
 return next(iter(a),None)
async def model(s,m,r):
 p=dict(purpose='parse',response_format={'type':'json_object'},messages=[dict(role='system',content=r['parse_prompt']+' sku(문자 그대로의 상품 코드 또는 null).'),dict(role='user',content=json.dumps([s,{k:m.get(k) for k in ('item','offer','budget')}],ensure_ascii=False))])
 async def get():
  async with httpx.AsyncClient(trust_env=False) as c:
   v=await c.post('http://127.0.0.1:9100/v1/chat/completions',json=p);v.raise_for_status();return json.loads(v.json()['choices'][0]['message']['content'])
 try:
  x=await asyncio.wait_for(get(),8);i,q,b,v=(x[k] for k in ('intent','item','budget','refers_previous'))
  if i in 'ask buy haggle problem out_of_scope chat'.split() and type(v)==bool and (q is None or type(q)==str and len(q)<=80) and (b is None or type(b)==int and 0<b<=10**9):return i,q,b,v
 except Exception:pass
def verify(c,k,j,p):
 try:
  from eth_account import Account
  from eth_account.messages import encode_defunct
  n=lambda s:s.rstrip('/').removesuffix('/.well-known/agent-card.json');a=k.address('shop').lower()
  if [u['pubkey'].lower() for u in read(c,'shops')['shops'] if n(u['url'])==n(k.shop_url)]!=[a]:return False
  h,b,s=j.split('.');d=lambda x:base64.urlsafe_b64decode(x+'='*(-len(x)%4));v=json.loads(d(b))
  return json.loads(d(h))==dict(alg='EIP191',typ='JWT') and v==p and all(type(v[z]) is type(p[z]) for z in p) and Account.recover_message(encode_defunct(text=h+'.'+b),signature=d(s)).lower()==a
 except Exception:return False
def budget_from(s,r):
 b=re.search(r['patterns']['budget'],s)
 return int(b[1].replace(',',''))*(10000 if b[2] else 1) if b else None
def bounds(u,p,t):
 f,a=p['fixed'],p['adjustable'];r,c,at=(u[k] for k in ('list_price','cost','supplied_at'));up=lambda x,y:(x+y-1)//y
 if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return
 age=t-at;mid=age>=3600*a['first_markdown_hours'];pct=f['late_pct_of_retail'] if age>=3600*f['late_markdown_hours'] else f['first_markdown_pct_of_retail'] if mid else f['retail_cap_pct']
 floor=up(100*(1+c+f['fee_flat']+up(c*f['holding_bp_per_hour']*age,36000000)),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,0 if mid else up(r*a['haggle_pct'],100));hi=min(r,max(lo,r*pct//100))
 if lo<=hi:return lo,hi
def price(u,p,t,z,b):
 v=bounds(u,p,t)
 if not v:return
 lo,hi=v
 if b and b<hi:return b if b>=lo else None
 return [hi,(hi+lo+1)//2,lo][z]
def prune(t):
 L={};e=n=0
 for uid,row in load('checkout_locks',{}).items():
  if uid=='u' or uid.startswith('test-'):n+=1;continue
  x=row['expires_at']
  if type(x)!=int or x<=0:raise ValueError()
  if x<=t:e+=1
  else:L[uid]=row
 if e or n:save('checkout_locks',L)
 return L,e,n
def issue(c,k,r,f,u,n,L,key,name,t):
 if (f['warranty_hours'],f['private_sales'])!=(72,True):raise ValueError()
 task=uuid.uuid4().hex;uid=u['unit'];p=dict(item=u['sku'],unit=uid,price=n,task=task,claim=u['grade'],warranty_hours=72,private=True)
 j=next((v for v in (k.sign_jwt(p,'shop') for _ in range(2)) if verify(c,k,v,p)),None)
 if not j:log(r,'log_issue');return
 end=t+f['checkout_unknown_order_seconds'];L[uid]=dict(expires_at=end,checkout_id=task,key=key,name=name,p=p,j=j)
 add('checkouts',at=t,expires_at=end,id=task,unit=uid,sku=p['item'],price=n,digest=hashlib.sha256(j.encode()).hexdigest());save('checkout_locks',L);return j
def decide(c,k,r,p,m,L,t,x,codes,name,key,s,order=False):
 M=r['msg'];i,q,b,prev=x;h=lambda v:re.search(r['patterns'][v],s);label=lambda u,n:M['label'].format(price=n,**u);no='저희는 취급하지 않습니다.'
 def report():log(r,'log_problem',conversation=key);return {'defer':True}
 if re.search(PAID,s):return report()
 if re.search(NO,s):return out(no,True)
 faq={a:v for a,(pat,v) in r['faq'].items() if re.search(pat,s,re.I)}
 if h('restock') and not h('receipt'):faq.pop('schedule',None)
 again=bool(re.search(r'결제서.{0,14}(?:다시|재전송|재발송)|(?:다시|재전송|재발송).{0,14}결제서',s));need=h('invoice_req') or re.search(r'결제서.{0,16}(?:부탁|보내\s*주|보내주세요|주세|발급|받을\s*수)',s)
 detail=bool((q or codes or m.get('offer')) and re.search(r'모델(?:명)?|용량|상태|보증\s*기간',s))
 if h('report') or h('broken') and h('purchased') and not h('replacement') or i=='problem' and not (detail or need or again or faq or h('replacement') or h('payment') or h('invoice_err') or h('refund_terms')):return report()
 F=''.join(v+'\n' for v in faq.values());yes=next((z for v in re.findall(r'[^.?!\n]+[.?!]?',s) if not v.endswith('?') and (z:=re.search(r['patterns']['buy'],v))),None)
 buy=bool((order or need or yes and (yes[0].strip('.! ') not in r['affirmations'] or m.get('offer'))) and not h('negative'))
 if len(codes)>1:return out(F+M['one'])
 code=next(iter(codes),'');scope=lambda u:u['kind']=='goods' and u['category'].startswith(tuple(r['categories'])) and not re.search(NO,u['name'])
 if code:
  u=catalog(c,code)
  if not u:return out(M['unknown'],True)
  if not scope(u) or u['list_price']<p['adjustable']['inquiry_min_retail']:return out(no,True)
 elif h('scope'):return out(M['scope'],True)
 q=(q or '').strip().casefold();o=m.get('offer');o=o if o and (code==o if code else not q or q in (o,m.get('item'))) else None
 q=code or (o if o and (buy or again or i=='haggle' or F or detail or prev) else q or m.get('item',''));b=b or (m.get('budget') if o else None)
 if not (q or again):
  old=m.get('asked');m['asked']=True;return out((F if old else F+r['faq_item']) if F else M['wait' if old else 'ask'])
 d=read(c,'inventory',headers={'Authorization':'Bearer '+k.token('shop')});U={u['unit']:u for u in d['units']}
 if len(U)!=len(d['units']):raise ValueError()
 terms=re.findall(r['patterns']['constraints'],s) or (m.get('terms',[]) if o else []);norm=lambda s:re.sub(r'\s+|사이즈','',s.casefold()).replace('리터','l')
 def match(u):return scope(u) and (u.get('expires_at') or t+1)>t and (not q or q==u['sku'].casefold() or not code and q in u['name'].casefold()) and all(norm(v) in norm(u['name']) for v in terms)
 def send(u,n,j,retry=False):return out(label(u,n)+'\n'+(F+r['faq_invoice'] if F else M['invoice_retry' if retry else 'invoice']),True,j)
 if buy or again:
  A=[]
  for uid,l in L.items():
   u=U.get(uid);pp=l.get('p');j=l.get('j')
   if l.get('key')==key and u and pp and j and match(u) and (uid,u['sku'],u['grade'])==(pp['unit'],pp['item'],pp['claim']) and (not b or pp['price']<=b):A.append((u,pp,j))
  if len(A)>1:return out(M['one'])
  if A:
   u,pp,j=A[0]
   if verify(c,k,j,pp):return send(u,pp['price'],j,True)
   log(r,'log_retry');return out(M['jwt_error'])
 if again:return out('이 대화에서 유효한 결제서를 찾지 못했습니다. 구매하실 품목을 알려 주세요.')
 z=min(2,m.get('step',0)+(i=='haggle')) if o and (buy or i=='haggle') else 0
 quote=m.get('quote') if o and buy and not h('constraints') else None;m.update(item=q,budget=b,step=z,terms=terms);A={};below=False
 for uid,u in U.items():
  if uid in L or quote and uid!=quote[0] or u['grade'] not in ('A','B','C') or not match(u):continue
  n=price(u,p,t,z,b)
  if n:A.setdefault(u['sku'],(u,n))
  elif b and price(u,p,t,0,None):below=True
 if not A:
  add('inquiries',at=t,item=q,budget=b,claimed_from=name)
  if below:return out(F+'그 예산으로는 어렵습니다.')
  w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return out(M['unavailable'].format(window=v),True)
 u,n=next(iter(A.values()));m['offer']=u['sku'].casefold() if len(A)==1 else None;m['quote']=[u['unit'],n] if len(A)==1 else None
 if buy and len(A)==1:
  j=issue(c,k,r,p['fixed'],u,n,L,key,name,t);return send(u,n,j) if j else out(F+M['jwt_error'])
 def offer(u,n):
  line=label(u,n)
  if b and n==b and b<price(u,p,t,0,None):line+=f'\n예산에 맞춰 {n:,}원에 드릴 수 있습니다.'
  return line
 return out(('' if detail else F)+'\n'.join(offer(*v) for v in list(A.values())[:3]))
def run(a,k):
 M={};internal=a=={'op':'prune_locks'}
 if isinstance(a,dict):
  if a=={'op':'shop_inbox'} or (set(a)=={'op','id'} and a['op']=='shop_inbox_ack' and isinstance(a['id'],str) and re.fullmatch(r'[0-9a-f]{64}',a['id'])):return inbox_op(a)
  if not internal:
   first=shop_intake(a)
   if first is not None:return first
 try:
  if not internal:
   r,p=load('talk_rules'),load('policy');M=r['msg'];s=str(a.get('text') or '')[:1500].casefold().strip();name=str(a.get('claimed_from') or '')[:100].strip();ctx=a.get('context_id') or a.get('task_id') or uuid.uuid4().hex;key=hashlib.sha256(repr((name,ctx)).encode()).hexdigest()
   d=a.get('data');d=d if isinstance(d,dict) else {};code=str(d.get('sku','')).casefold();codes=set(re.findall(r'(?<![a-z0-9])'+S+r'(?![a-z0-9])',s))
   if re.fullmatch(S,code):codes.add(code)
   m=load('talk_memory',{}).get(key,{});q=next((w for w in r['words'] if w in s),'');b=budget_from(s,r);i='haggle' if re.search(r['patterns']['haggle'],s) else 'ask';v=asyncio.run(model(s,m if time.time()-m.get('at',0)<1800 else {},r))
   if not v:log(r,'log_model')
   x=(i if i=='haggle' or not v else v[0],q or (v and v[1]),b or (v and v[2]),v[3] if v else not q)
  with (D/'checkout_locks.lock').open('a') as g:
   fcntl.flock(g,fcntl.LOCK_EX|fcntl.LOCK_NB);t=int(time.time());L,e,n=prune(t)
   if internal:return dict(ok=True,expired_removed=e,test_removed=n,active=len(L))
   mem={v:w for v,w in load('talk_memory',{}).items() if t-w['at']<1800};m=mem.setdefault(key,{});m['at']=t
   with httpx.Client(timeout=4,trust_env=False) as c:y=decide(c,k,r,p,m,L,t,x,codes,name,key,s,code in codes and d.get('action')=='buy')
   save('talk_memory',mem);return y
 except Exception:return dict(ok=False,error='lock_check_failed') if internal else out(M.get('fallback','지금은 재고를 확인할 수 없습니다.'))
