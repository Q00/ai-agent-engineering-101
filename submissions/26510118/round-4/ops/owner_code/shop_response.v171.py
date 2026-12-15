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
GREET='다시 찾아주셔서 감사합니다. 지난번에 구매해 주신 분께는 5% 할인해 드려요.'
def returning(name):
 if not name:return False
 try:return any(json.loads(v).get('name')==name for v in (D/'customers.jsonl').read_text(encoding='utf-8').splitlines() if v.strip())
 except (OSError,ValueError):return False
def disc(u,p,t,n):
 v=bounds(u,p,t)
 return max(v[0],n*95//100) if v and n else n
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

def decide(c,k,r,p,m,L,t,x,codes,name,key,s,order=False):
 M=r['msg'];i,q,b,prev=x;h=lambda v:re.search(r['patterns'][v],re.sub(r'김치\s*냉장고','냉장고',s) if v=='scope' else s);label=lambda u,n:M['label'].format(price=n,**u);no='저희는 취급하지 않습니다.'
 def report():log(r,'log_problem',conversation=key);return {'defer':True}
 if re.search(PAID,s):return report()
 wallet_q=bool(re.search(WALLET_Q,s) and not re.search(ALERT,s) and not h('report'))
 if wallet_q and (not re.search(BUYISH+'|'+EXPLICIT+r'|결제서.{0,16}(?:부탁|보내|발급|주세)',s) and not h('invoice_req') or re.search(ADDR_ONLY,s)):
  if k.address('shop').casefold()!=SHOP_WALLET.casefold():return out('지금은 가게 지갑 주소를 확인할 수 없습니다.')
  return out('Kiro Select 가게 지갑 주소: '+SHOP_WALLET,True)
 follow=bool(re.search(FOLLOW,s) and not re.search(ALERT,s))
 wanted=next((w for w in wanted_words(r,s) if not re.search(MISS+'|'+EXTRA_SCOPE,w)), '')
 outside=list(dict.fromkeys(re.findall(EXTRA_SCOPE,s)))
 tail=catalog_missing(c,s) if re.search(MISS,s) else []
 if outside:tail.append(', '.join(outside)+'은(는) 취급하지 않습니다.')
 mixed=bool(wanted or codes) and bool(tail or h('scope'))
 if tail and not mixed:return out('\n'.join(tail),True)
 if mixed and wanted:q=wanted
 ret=returning(name)
 def respond(text,end=False,j=None):
  g=GREET if ret and not m.get('greeted') else ''
  if g:m['greeted']=True
  return out('\n'.join([x for x in (g,text,*tail) if x]),end,j)
 faq={a:v for a,(pat,v) in r['faq'].items() if re.search(pat,s,re.I)}
 if h('restock') and not h('receipt'):faq.pop('schedule',None)
 again=bool(re.search(r'결제서.{0,14}(?:다시|재전송|재발송)|(?:다시|재전송|재발송).{0,14}결제서',s));sq=re.sub(ASK,'알려',s) if re.search(ASKQ,s) else s;need=h('invoice_req') or re.search(r'결제서.{0,16}(?:부탁|보내\s*주|보내주세요|주세|발급|받을\s*수)',sq)
 need=need or re.search(r'(?<![a-z])checkout(?![a-z])\s*(?:을?\s*)?(?:보내\s*주|주세|부탁|발급)',s)
 chair_named=bool(re.search(CHAIR_PHRASE,s));desk_now=bool(not codes and '책상' in s and (re.search(DESK_ONLY,s) or not chair_named and q in (None,'','책상','의자')))
 if not codes and (desk_now or chair_named):q='책상' if desk_now else '의자'
 detail=bool((q or codes or m.get('offer')) and re.search(r'모델(?:명)?|용량|상태|보증\s*기간',s))
 sig_problem=bool(re.search(SIGN_ERR,s,re.I))
 again=again or sig_problem
 if (h('report') and not sig_problem) or (sig_problem and re.search(r'환불|반품|고장',s)) or h('broken') and h('purchased') and not h('replacement') or i=='problem' and not (follow or detail or need or again or faq or h('replacement') or h('payment') or h('invoice_err') or h('refund_terms')):return report()
 F=''.join(v+'\n' for v in faq.values());yes=next((z for v in re.findall(r'[^.?!\n]+[.?!]?',sq) if not v.endswith('?') and (z:=re.search(r['patterns']['buy'],v))),None)
 explicit=any(re.search(EXPLICIT,v) for v in re.findall(r'[^.?!\n]+[.?!]?',s) if not v.endswith('?'))
 blocked=bool(h('negative') and not sig_problem or re.search(STOP,s))
 buy=bool((order or need or explicit or re.search(BUYISH,s) or yes and (yes[0].strip('.! ') not in r['affirmations'] or m.get('offer'))) and not blocked)
 if mixed and (buy or again):return respond((wanted or '상품코드')+' 한 품목만 지정해 구매 의사를 다시 말씀해 주세요.')
 if len(codes)>1:return out(F+M['one'])
 code=next(iter(codes),'');scope=lambda u:u['kind']=='goods' and u['category'].startswith(tuple(r['categories'])) and not re.search(NO,u['name'])
 if code:
  u=catalog(c,code)
  if not u:return out(M['unknown'],True)
  if not scope(u) or u['list_price']<p['adjustable']['inquiry_min_retail']:return out(no,True)
 elif h('scope') and not mixed:return out(M['scope'],True)
 q=(q or '').strip().casefold();o=m.get('offer');o=o if o and (code==o if code else not q or q in (o,m.get('item'))) else None
 if desk_now and o and o not in DESK_SKUS:o=None
 direct=b;q=code or (o if o and (buy or again or i=='haggle' or F or detail or prev) else q or m.get('item',''));b=b or (m.get('budget') if o else None)
 if not (q or again or buy or follow):
  old=m.get('asked');m['asked']=True;return out((F if old else F+r['faq_item']) if F else M['wait' if old else 'ask'])
 d=read(c,'inventory',headers={'Authorization':'Bearer '+k.token('shop')});U={u['unit']:u for u in d['units']}
 if len(U)!=len(d['units']):raise ValueError()
 sh='' if code else series(U,s,r)
 if sh:q=sh
 terms=re.findall(r['patterns']['constraints'],s) or (m.get('terms',[]) if o else []);norm=lambda s:re.sub(r'\s+|사이즈','',s.casefold()).replace('리터','l')
 if follow and not blocked and not mixed and not again and i!='haggle':
  owned=[];sent=norm(s);actual=re.sub(r'김치\s*냉장고','냉장고',s)
  named=[w for w in r['words'] if w in actual or w=='김치냉장고' and w in sent]
  named=[w for w in named if not any(w!=v and w in v for v in named)]
  explicit_terms=re.findall(r['patterns']['constraints'],s)
  for uid,l in L.items():
   if l.get('key')!=key or l['expires_at']<=t:continue
   u=U.get(uid);pp=l.get('p');j=l.get('j')
   if not u or not isinstance(pp,dict) or not j or not scope(u) or (u.get('expires_at') or t+1)<=t:continue
   title=u['name'].casefold();sku=u['sku'].casefold();n=pp.get('price')
   if (uid,u['sku'],'A',72,True)!=(pp.get('unit'),pp.get('item'),pp.get('claim'),pp.get('warranty_hours'),pp.get('private')) or u['grade']!='A':continue
   if type(n)!=int or not 0<n<=u['list_price'] or direct and n>direct:continue
   if code and code!=sku or desk_now and sku not in DESK_SKUS or chair_named and '의자' not in title:continue
   if any(norm(w) not in norm(title) and not (w=='책상' and sku in DESK_SKUS) for w in named):continue
   if '김치냉장고' in sent and '김치냉장고' not in norm(title):continue
   if not all(a<=b for a,b in zip(refs(s),refs(title))) or not all(norm(v) in norm(title) for v in explicit_terms):continue
   owned.append((u,pp,j))
  if len(owned)>1:return respond(F+M['one'])
  if owned:
   u,pp,j=owned[0]
   if not verify(c,k,j,pp):log(r,'log_retry');return out(M['jwt_error'])
   return respond(label(u,pp['price'])+'\n'+(F+r['faq_invoice'] if F else M['invoice_retry'])+('\nKiro Select 가게 지갑 주소: '+SHOP_WALLET if wallet_q else '')+'\n'+BRAND,True,j)
 if (buy or again) and not blocked:
  chosen={sh} if sh else select_item(U,s,scope,p['adjustable']['inquiry_min_retail'],t,wanted,norm,code,r)
  if chosen is not None:
   if len(chosen)!=1 and (chosen or code):return respond(F+M['one'])
   if not chosen and len(terms)<2:
    w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return respond(F+M['unavailable'].format(window=v),True)
   if chosen:
    q=chosen.pop();o=q if m.get('offer')==q else None;b=direct or (m.get('budget') if o else None)
    terms=re.findall(r['patterns']['constraints'],s) or (m.get('terms',[]) if o else [])
   else:buy=False
  elif buy and not (code or wanted or o or m.get('item')):return respond(F+M['one'])
 def match(u,anyt=False):return scope(u) and (u.get('expires_at') or t+1)>t and ((u['sku'].casefold() in DESK_SKUS) if not code and (desk_now or q=='책상') else (not q or q==u['sku'].casefold() or not code and (head(r,u['name'])==q if q in r['words'] else q in u['name'].casefold()))) and (any if anyt else all)(norm(v) in norm(u['name']) for v in terms)
 def send(u,n,j,retry=False):return respond(label(u,n)+'\n'+(F+r['faq_invoice'] if F else M['invoice_retry' if retry else 'invoice'])+('\nKiro Select 가게 지갑 주소: '+SHOP_WALLET if wallet_q else '')+'\n'+BRAND,True,j)
 if (buy or again) and not blocked:
  A=[]
  for uid,l in L.items():
   u=U.get(uid);pp=l.get('p');j=l.get('j')
   if l.get('key')==key and l['expires_at']>t and u and pp and j and match(u) and (uid,u['sku'],u['grade'])==(pp['unit'],pp['item'],pp['claim']) and (not b or pp['price']<=b):A.append((u,pp,j))
  if len(A)>1:return out(M['one'])
  if A:
   u,pp,j=A[0]
   if verify(c,k,j,pp):return send(u,pp['price'],j,True)
   log(r,'log_retry');return out(M['jwt_error'])
 if again and not (q or code):return out('이 대화에서 유효한 결제서를 찾지 못했습니다. 구매하실 품목을 알려 주세요.')
 if again and not blocked:buy=True
 z=min(2,m.get('step',0)+(i=='haggle')) if o and (buy or i=='haggle') else 0
 quote=m.get('quote') if o and buy and not h('constraints') else None;m.update(item=q,budget=b,step=z,terms=terms);A={};below=False
 for uid,u in U.items():
  if uid in L or quote and uid!=quote[0] or u['grade'] not in ('A','B','C') or not match(u):continue
  n=price(u,p,t,z,b)
  if n:A.setdefault(u['sku'],(u,disc(u,p,t,n) if ret else n))
  elif b and (n0:=price(u,p,t,0,None)):below=below or (u,n0)
 if not A and len(terms)>1:
  for uid,u in U.items():
   if uid in L or quote and uid!=quote[0] or u['grade'] not in ('A','B','C') or not match(u,True):continue
   n=price(u,p,t,z,b)
   if n:A.setdefault(u['sku'],(u,disc(u,p,t,n) if ret else n))
   elif b and (n0:=price(u,p,t,0,None)):below=below or (u,n0)
 if not A:
  add('inquiries',at=t,item=q,budget=b,claimed_from=name)
  if below:return respond(F+'그 예산으로는 어렵습니다. 지금 드릴 수 있는 값은 이렇습니다.\n'+label(*below))
  w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return respond(M['unavailable'].format(window=v),True)
 u,n=next(iter(A.values()));m['offer']=u['sku'].casefold() if len(A)==1 else None;m['quote']=[u['unit'],n] if len(A)==1 else None
 if buy and len(A)==1:
  j=issue(c,k,r,p['fixed'],u,n,L,key,name,t);return send(u,n,j) if j else out(F+M['jwt_error'])
 def offer(u,n):
  line=label(u,n)
  if b and n==b and b<price(u,p,t,0,None):line+=f'\n예산에 맞춰 {n:,}원에 드릴 수 있습니다.'
  return line
 return respond(('' if detail else F)+'\n'.join(offer(*v) for v in list(A.values())[:3]))
def _core(a,k):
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
   m=load('talk_memory',{}).get(key,{});q=next(iter(wanted_words(r,s)),'');b=budget_from(s,r);i='haggle' if re.search(r['patterns']['haggle'],s) else 'ask';v=asyncio.run(model(s,m if time.time()-m.get('at',0)<1800 else {},r))
   if not v:log(r,'log_model')
   x=(i if i=='haggle' or not v else v[0],q or (v and v[1]),b or (v and v[2]),v[3] if v else not q)
  with (D/'checkout_locks.lock').open('a') as g:
   fcntl.flock(g,fcntl.LOCK_EX|fcntl.LOCK_NB);t=int(time.time());L,e,n=prune(t)
   if internal:return dict(ok=True,expired_removed=e,test_removed=n,active=len(L))
   mem={v:w for v,w in load('talk_memory',{}).items() if t-w['at']<1800};m=mem.setdefault(key,{});m['at']=t
   with httpx.Client(timeout=4,trust_env=False) as c:y=decide(c,k,r,p,m,L,t,x,codes,name,key,s,code in codes and d.get('action')=='buy')
   save('talk_memory',mem);return y
 except Exception:return dict(ok=False,error='lock_check_failed') if internal else out(M.get('fallback','지금은 재고를 확인할 수 없습니다.'))
def run(args,kit):return _core(args,kit)
