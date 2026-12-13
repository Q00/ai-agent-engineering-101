import asyncio,base64,fcntl,hashlib,json,os,re,time,uuid
from pathlib import Path
import httpx
D=Path('data');B='https://market.ourolabs.ai/api/';S=r'g[0-9a-f]{8}'
SIGN_ERR=r'(?:서명|\bsignature\b).{0,35}(?:오류|실패|유효하지\s*않|(?:확인|검증).{0,6}(?:안\s*되|안\s*됩|않|못|불가)|invalid|failed|failure|mismatch)|(?:invalid|failed|failure).{0,25}\bsignature\b'
DESK_SKUS=frozenset(('g02a83f63','g1f5b4f3b','g872a6c14','g0a6afe01'))
CHAIR_PHRASE=r'책상\s*의자'
DESK_ONLY=r'책상\s*(?:자체|만|을?\s*교체)|의자(?:는|가|를)?\s*(?:말고|필요\s*없|아니)'
SHOP_WALLET='0x2df8766BaC5cB2f82e7AA90553902C67a7e2080B'
WALLET_Q=r'지갑\s*주소(?:와|과|랑|및)[^.?!\n]{0,40}(?:알려|보내|주세요|부탁|확인)|지갑\s*주소(?:만|를|가|는|도)?\s*(?:알려|보내|주세요|부탁|확인|어디|뭔|무엇|맞|인가요|[?？]|$)'
FOLLOW=r'(?:이|그|해당)\s*[^.!?\n]{1,40}(?:보증|배송|설치|상태|모델|용량|가격|등급)|결제서.{0,25}(?:받았|확인|있는데)|(?:조건|가격).{0,18}(?:괜찮|동의|확인했)|(?:구매|결제)\s*(?:하려|진행하려|하면|해도|방법|금액)'
ALERT=r'환불|반품|고장\s*(?:났|입니다)|(?:입금|송금|정산|결제).{0,12}(?:오류|실패|잘못|안 됐)|(?:지갑|주소).{0,16}(?:바꿔|변경|교체|다른)'
NEG=r'\s*(?:이|가|은|는|을|를)?\s*(?:아니|말고|필요\s*없|찾는\s*(?:물건|게|것)이?\s*아니)'
BUYISH=r'구매\s*(?:를\s*)?(?:검토|고려|진행|하려|할\s*(?:게|예정|생각))|(?:으)?로\s*구매|사려고|살\s*(?:생각|의향|예정)|구매\s*의향'
ASK=r'알려\s*주'
ADDR_ONLY=r'주소만|보내실\s*필요(?:는|가)?\s*없|필요\s*없(?:고|어요|습니다)'
ASKQ=r'결제서[^.?!\n]{0,12}(?:가격|금액|최종|조건|내용|정보|방법)[^.?!\n]{0,8}알려'
SERIES_STOP=('일반형','무료설치','방문설치','설치배송','스프링','삼성','지누스','캐리어','장인가구','클라우드백')
def wanted_words(r,s):return [w for w in r['words'] if s.count(w)>len(re.findall(re.escape(w)+NEG,s))]
def head(r,name):
 n=name.casefold();hit=[(n.rfind(w),w) for w in r['words'] if w in n]
 return max(hit)[1] if hit else ''
def series(U,s,r):
 tok={}
 for u in U.values():
  for w in set(re.findall(r'[가-힣]{3,}|[a-z]{4,}',u['name'].casefold()))-set(r['words'])-set(SERIES_STOP):tok.setdefault(w,set()).add(u['sku'].casefold())
 if refs(s)[0]:return ''
 n={}
 for w,v in tok.items():
  if len(v)==1 and w in s:x=next(iter(v));n[x]=n.get(x,0)+1
 best=[x for x,c in n.items() if c>=2]
 return best[0] if len(best)==1 else ''
def customer_tag(name):
 if type(name) is str and 1<=len(name)<=100 and name==name.strip() and not re.search(r'[\x00-\x1f\x7f]',name):return {'claimed_name':name}
 return {}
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
 add('checkouts',at=t,expires_at=end,id=task,unit=uid,sku=p['item'],price=n,digest=hashlib.sha256(j.encode()).hexdigest(),**customer_tag(name));save('checkout_locks',L);return j

ABSENT='그 품목은 시장 카탈로그에 없어 어느 가게도 들일 수 없습니다.'
BRAND='A등급만 들이는 Kiro Select입니다. 가구·가전이 필요할 때 다시 찾아 주세요. 72시간 보증, 배송·설치비 없음.'
MISS=r'세탁기|가스레인지|다리미|휴대\s*(?:전화|폰)|스마트폰|핸드폰|노트북|제습기'
EXTRA_SCOPE=r'세제|계란|달걀|모종|주전자'
EXPLICIT=r'살\s*게요|사\s*겠(?:습니다|어요)|구매\s*(?:할\s*게요|하겠습니다|하겠어요)|(?:으)?로\s*하겠습니다'
STOP=r'안\s*(?:살|사|구매)|사지\s*않|구매\s*(?:안|하지\s*않)|결제서.{0,10}(?:말아|보내지\s*마)'

def catalog_missing(c,s):
 x=read(c,'catalog')
 if isinstance(x,dict):x=next((x[z] for z in ('items','catalog','skus','products') if z in x),x)
 if isinstance(x,dict):x=list(x.values())
 if not isinstance(x,list) or not x or any(not isinstance(v,dict) or not isinstance(v.get('name'),str) for v in x):raise ValueError('catalog unavailable')
 norm=lambda v:re.sub(r'\s+','',v.casefold());names=[norm(v['name']) for v in x];result=[]
 for q in dict.fromkeys(re.findall(MISS,s)):
  phones=('휴대전화','휴대폰','스마트폰','핸드폰');words=phones if norm(q) in phones else (norm(q),)
  result.append(q+(': 해당 품목은 현재 판매하지 않습니다.' if any(w in n for w in words for n in names) else ': '+ABSENT))
 return result

def refs(s):
 pat=r'(?<![a-z0-9.])(\d+(?:\.\d+)?)\s*(리터|인치|inch|kg|mm|cm|l)(?![a-z0-9])'
 units={'리터':'l','인치':'inch'}
 sizes={(n,units.get(u,u)) for n,u in re.findall(pat,s)} | {(re.sub(r'\s+','',w),'bed') for w in re.findall(r'슈퍼\s*싱글|라지\s*킹|퀸|킹|더블|싱글',s)}
 models={w for w in re.findall(r'(?<![a-z0-9])[a-z0-9][a-z0-9-]{2,31}(?![a-z0-9])',re.sub(pat,' ',s)) if re.search('[a-z]',w) and re.search(r'\d',w) and not re.fullmatch(S,w)}
 brands={w for w in ('삼성','캐리어','위니아','다이슨','쿠쿠','쿠첸','코웨이','필립스','샤오미','지누스','한샘','이케아','일룸','시몬스','에이스','위닉스','소니','로보락','테팔','발뮤다','에몬스','애플') if w in s}
 if '엘지' in s or re.search(r'(?<![a-z0-9])lg(?![a-z0-9])',s):brands.add('lg')
 return models,sizes,brands

def select_item(U,s,scope,min_price,t,kind,norm,code,R0=None):
 R=refs(s);ns=norm(s);exact=set();matches=set()
 for u in U.values():
  if not scope(u) or u['list_price']<min_price or (u.get('expires_at') or t+1)<=t:continue
  title=u['name'].casefold();sku=u['sku'].casefold()
  if len(norm(title))>=5 and norm(title) in ns:exact.add(sku)
  if any(R) and (not kind or (head(R0,title)==kind if R0 else kind in title)) and all(a<=b for a,b in zip(R,refs(title))):matches.add(sku)
 v=(exact & matches if any(R) else exact) if exact else matches if any(R) else None
 return v & {code} if code and v is not None else v

def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}
