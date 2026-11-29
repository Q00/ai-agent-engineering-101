FAQ2={'pickup':[r'수거|폐기|폐가전|회수','기존 제품 수거·폐기는 해 드리지 못해요. 기존 제품은 직접 처리해 주셔야 합니다.'],
 'size':[r'치수|크기|규격|가로|세로|높이|깊이|사이즈(?:가|는|를|도|와|랑)?\s*(?:어떻|알려|얼마|몇|확인)','크기는 상품명에 적힌 규격(사이즈·용량·인치)으로 안내드려요. 상세 치수표는 시장 카탈로그에 없어 따로 드리지 못합니다.'],
 'new':[r'새\s*(?:제품|상품|것)|신품|미개봉|중고|리퍼|전시','새 제품 여부는 시장이 따로 표시하지 않아 상태 등급으로 안내드려요. 저희는 A등급(가장 좋은 상태)만 들이고, 안내한 현재 등급이 결제서에도 그대로 적힙니다.'],
 'maker':[r'제조사|무상\s*(?:수리|as)','제조사 보증은 저희가 약속드릴 수 없어요. 저희 가게의 72시간 보증은 책임지고 지킵니다.'],
 'returns':[r'반품|교환','반품·교환은 72시간 보증으로 처리해요. 그 안에 고장 나면 교환 대신 받은 금액 그대로 환불해 드립니다.']}
CATS_FIX={'컴퓨터>':'컴퓨터/비디오게임>'}
PCW=r'(?<![a-z0-9])(?:조립\s*)?(?:pc|피씨)(?![a-z0-9])|데스크\s*(?:탑|톱)'
ORDER=r'(?<![a-z0-9])o-[0-9a-f]{12}(?![0-9a-f])'
BROKE=r'고장\s*(?:났|나서|난|입니다|이에요)|불량(?:이|입니다|이에요|품)|작동하지\s*않|안\s*켜'
CLAIMV=r'(?:환불|교환|보증\s*처리).{0,15}?(?:해\s*주|처리|요청|부탁|어떻게|진행|받을|해야)'
PURCH=r'산\s*지|샀|구매한|구입한|(?:구매|구입)\s*후|저번에|지난번에|주문\s*번호|영수증|송금\s*내역|받은\s*(?:지|뒤|후)|결제\s*(?:거래\s*)?해시|거래\s*해시|원\s*결제액|기존\s*(?:주문|결제)'
REFST=r'환불.{0,12}?(?:처리\s*(?:됐|되었|여부|상황|해)|완료|됐는지|되었는지|들어오|입금|송금|보내\s*주|해\s*주)'
NEGW=r'\s*(?:이|가|은|는|을|를)?\s*(?:아니|아닙|말고(?!도)|필요\s*없|찾는\s*(?:물건|게|것)이?\s*(?:아니|아닙))'
NEGT=r'(?:은|는|도)\s*(?:찾는\s*(?:물건|게|것)이?\s*(?:아니|아닙)|필요\s*(?:없|하지\s*않)|권하지\s*않|안\s*(?:살\s*(?:게|거|래)|사(?:요|겠|고|려|지)))|(?<=[가-힣])(?:으)?로\s*대신\s*(?:하진|하지는|하지)\s*않|(?<=[가-힣])\s*(?:은|는)?\s*말고(?!도)'
BOUND=r'[.?!\n,]|(?:에는|는데|지만|으면|다면|면서|니까|아니니|으니)\s|(?:하|시|있|없|주|되|않|았|었|겠)고\s|(?:나|해|와|어|아|져|여)서\s'
def neg_spans(s):
 v=[]
 for x in re.finditer(NEGT,s):
  cut=max([0]+[y.end() for y in re.finditer(BOUND,s[:x.start()])])
  if x.start()-cut<=30:v.append((cut,x.start()))
 return v
def wanted_words(r,s):
 sp=neg_spans(s)
 return [w for w in r['words'] if any(not re.match(re.escape(w)+NEGW,s[i:]) and not any(a<=i<b for a,b in sp) for i in (y.start() for y in re.finditer(re.escape(w),s)))]
def rules181(r):return dict(r,categories=[CATS_FIX.get(c,c) for c in r['categories']],faq={**r['faq'],**FAQ2})
def greet_key(name):return 'greet:'+hashlib.sha256(name.encode()).hexdigest()[:32] if name else ''
def claim(s):return bool(re.search(ORDER,s) or re.search(REFST,s) or (re.search(BROKE,s) or re.search(CLAIMV,s)) and re.search(PURCH,s))
BODY='시장 카탈로그에는 그 본체가 없고 액세서리만 있어 어느 가게도 팔 수 없습니다.'
def norm182(r,s):
 s=re.sub(r'텔레비전|티비','tv',s)
 if '본체' in s and not re.search(MISS,s) and not wanted_words(r,s) and re.search(r'사양|cpu|그래픽|게이밍|게임용|조립|윈도우|ram|ssd|메모리',s) and not re.search(r'태블릿|아이패드|게임기|콘솔|프린터|카메라',s):s=s.replace('본체','컴퓨터 본체',1)
 return s
def catalog_missing(c,s):
 x=read(c,'catalog')
 if isinstance(x,dict):x=next((x[z] for z in ('items','catalog','skus','products') if z in x),x)
 if isinstance(x,dict):x=list(x.values())
 if not isinstance(x,list) or not x or any(not isinstance(v,dict) or not isinstance(v.get('name'),str) for v in x):raise ValueError('catalog unavailable')
 norm=lambda v:re.sub(r'\s+','',v.casefold());names=[norm(v['name']) for v in x];big=[norm(v['name']) for v in x if type(v.get('list_price')) is int and v['list_price']>=100000];result=[]
 for q in dict.fromkeys(re.findall(MISS,s)):
  phones=('휴대전화','휴대폰','스마트폰','핸드폰');body=norm(q) in phones or norm(q)=='노트북';words=phones if norm(q) in phones else (norm(q),)
  hit=any(w in n for w in words for n in (big if body else names))
  result.append(q+(': 해당 품목은 현재 판매하지 않습니다.' if hit else ': '+(BODY if body else ABSENT)))
 return result
GREET='다시 찾아주셔서 감사합니다. 지난번에 구매해 주신 분께는 5% 할인해 드려요.'
def returning(name):
 if not name:return False
 try:return any(json.loads(v).get('name')==name for v in (D/'customers.jsonl').read_text(encoding='utf-8').splitlines() if v.strip())
 except (OSError,ValueError):return False
def disc(u,p,t,n):
 v=bounds(u,p,t)
 return max(v[0],n*95//100) if v and n else n
MAIN=frozenset(('G4e4eabdb','G84e88e11','G0667d440','G59e3e5ff'))
TRIAL_PCT=90
def bounds(u,p,t):
 f,a=p['fixed'],p['adjustable'];r,c,at=(u[k] for k in ('list_price','cost','supplied_at'));up=lambda x,y:(x+y-1)//y
 if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return
 age=t-at;mid=age>=3600*a['first_markdown_hours'];pct=f['late_pct_of_retail'] if age>=3600*f['late_markdown_hours'] else f['first_markdown_pct_of_retail'] if mid else f['retail_cap_pct']
 base=0 if mid else up(r*a['haggle_pct'],100)
 if u.get('sku') in MAIN:
  floor=up(100*(1+c+f['fee_flat']+up(c*f['holding_bp_per_hour']*age,36000000)),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,base);hi=min(r,max(lo,r*pct//100))
 else:
  floor=up(100*(1+c+f['fee_flat']),100-f['fee_pct']-f['refund_risk_pct'])
  e=((a.get('restock_targets') or {}).get(u.get('sku')) or {}).get('expected_price')
  lo=max(floor,min(base,e) if type(e) is int and e>0 else base);hi=min(r,max(lo,r*min(pct,TRIAL_PCT)//100))
 if lo<=hi:return lo,hi
def decide(c,k,r,p,m,L,t,x,codes,name,key,s,order=False):
 M=r['msg'];i,q,b,prev=x;h=lambda v:re.search(r['patterns'][v],re.sub(r'김치\s*냉장고','냉장고',s) if v=='scope' else s);label=lambda u,n:M['label'].format(price=n,**u);no='저희는 취급하지 않습니다.'
 def report():log(r,'log_problem',conversation=key);return {'defer':True}
 if re.search(PAID,s):return report()
 ret=returning(name)
 if ret and claim(s):return report()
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
 def respond(text,end=False,j=None):
  g=GREET if ret and not m.get('greeted') else ''
  if g:m['greeted']=True
  return out('\n'.join([x for x in (g,text,*tail) if x]),end,j)
 def pr(u,z,b):
  if not ret:return price(u,p,t,z,b)
  v=bounds(u,p,t);n=price(u,p,t,z,None)
  if not v or not n:return
  n=max(v[0],n*95//100)
  return (b if b>=v[0] else None) if b and b<n else n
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
   if code and not chosen and not any(u['sku'].casefold()==code and scope(u) for u in U.values()):
    add('inquiries',at=t,item=code,budget=b,claimed_from=name);w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return respond(F+M['unavailable'].format(window=v),True)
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
  n=pr(u,z,b)
  if n:A.setdefault(u['sku'],(u,n))
  elif b and (n0:=pr(u,0,None)):below=below or (u,n0)
 if not A and len(terms)>1:
  for uid,u in U.items():
   if uid in L or quote and uid!=quote[0] or u['grade'] not in ('A','B','C') or not match(u,True):continue
   n=pr(u,z,b)
   if n:A.setdefault(u['sku'],(u,n))
   elif b and (n0:=pr(u,0,None)):below=below or (u,n0)
 if not A:
  add('inquiries',at=t,item=q,budget=b,claimed_from=name)
  if below:return respond(F+'그 예산으로는 어렵습니다. 지금 드릴 수 있는 값은 이렇습니다.\n'+label(*below))
  w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return respond(M['unavailable'].format(window=v),True)
 u,n=next(iter(A.values()));m['offer']=u['sku'].casefold() if len(A)==1 else None;m['quote']=[u['unit'],n] if len(A)==1 else None
 if buy and len(A)==1:
  j=issue(c,k,r,p['fixed'],u,n,L,key,name,t);return send(u,n,j) if j else out(F+M['jwt_error'])
 def offer(u,n):
  line=label(u,n)
  if b and n==b and b<pr(u,0,None):line+=f'\n예산에 맞춰 {n:,}원에 드릴 수 있습니다.'
  return line
 return respond(F+'\n'.join(offer(*v) for v in list(A.values())[:3]))
def _core(a,k):
 M={};internal=a=={'op':'prune_locks'}
 if isinstance(a,dict):
  if a=={'op':'shop_inbox'} or (set(a)=={'op','id'} and a['op']=='shop_inbox_ack' and isinstance(a['id'],str) and re.fullmatch(r'[0-9a-f]{64}',a['id'])):return inbox_op(a)
  if not internal:
   first=shop_intake(a)
   if first is not None:return first
 try:
  if not internal:
   r,p=rules181(load('talk_rules')),load('policy');M=r['msg'];s=norm182(r,re.sub(PCW,'컴퓨터',str(a.get('text') or '')[:1500].casefold().strip()));name=str(a.get('claimed_from') or '')[:100].strip();ctx=a.get('context_id') or a.get('task_id') or uuid.uuid4().hex;key=hashlib.sha256(repr((name,ctx)).encode()).hexdigest()
   d=a.get('data');d=d if isinstance(d,dict) else {};code=str(d.get('sku','')).casefold();codes=set(re.findall(r'(?<![a-z0-9])'+S+r'(?![a-z0-9])',s))
   if re.fullmatch(S,code):codes.add(code)
   m=load('talk_memory',{}).get(key,{});q=next(iter(wanted_words(r,s)),'');b=budget_from(s,r);i='haggle' if re.search(r['patterns']['haggle'],s) else 'ask';v=asyncio.run(model(s,m if time.time()-m.get('at',0)<1800 else {},r))
   if not v:log(r,'log_model')
   x=(i if i=='haggle' or not v else v[0],q or (v and v[1]),b or (v and v[2]),v[3] if v else not q)
  with (D/'checkout_locks.lock').open('a') as g:
   fcntl.flock(g,fcntl.LOCK_EX|fcntl.LOCK_NB);t=int(time.time());L,e,n=prune(t)
   if internal:return dict(ok=True,expired_removed=e,test_removed=n,active=len(L))
   mem={v:w for v,w in load('talk_memory',{}).items() if t-w['at']<1800};m=mem.setdefault(key,{});m['at']=t
   gk=greet_key(name)
   if gk and mem.get(gk,{}).get('greeted'):m['greeted']=True
   with httpx.Client(timeout=4,trust_env=False) as c:y=decide(c,k,r,p,m,L,t,x,codes,name,key,s,code in codes and d.get('action')=='buy')
   if gk and m.get('greeted'):mem[gk]=dict(at=t,greeted=True)
   save('talk_memory',mem);return y
 except Exception:return dict(ok=False,error='lock_check_failed') if internal else out(M.get('fallback','지금은 재고를 확인할 수 없습니다.'))
def run(args,kit):return _core(args,kit)
