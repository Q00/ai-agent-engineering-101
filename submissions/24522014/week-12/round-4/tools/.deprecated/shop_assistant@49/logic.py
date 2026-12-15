import httpx,time,re,json,math,datetime
def kst(e):
 if e is None:return ''
 d=datetime.datetime.fromtimestamp(float(e),datetime.timezone(datetime.timedelta(hours=9)))
 return ' 유통기한 '+str(d.month)+'월 '+str(d.day)+'일 '+('%02d:%02d'%(d.hour,d.minute))
RES='reserved.json'
TEST=[False]
def load_res():
 try:
  with open(RES,encoding='utf-8') as f:d=json.load(f)
 except Exception:d={}
 n=time.time()
 return {x:v for x,v in d.items() if n-float(v[0])<150}
def save_res(d):
 try:
  if TEST[0]:raise ValueError('test')
  with open(RES,'w',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False)
 except Exception:pass
REC='recent_item.json'
def load_rec():
 try:
  with open(REC,encoding='utf-8') as f:return json.load(f)
 except Exception:return {}
def save_rec(d):
 try:
  if TEST[0]:raise ValueError('test')
  with open(REC,'w',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False)
 except Exception:pass
def tune(sku=None):
 try:
  with open('tuning.json',encoding='utf-8') as f:d=json.load(f)
  v=float((d.get('sku_factor') or {}).get(str(sku),d.get('price_factor',1)) or 1)
 except Exception:v=1.0
 return min(1.05,max(0.90,v))
def log_none(t):
 try:
  if TEST[0]:raise ValueError('test')
  with open('demand_log.json','a',encoding='utf-8') as f:f.write(json.dumps({'time':int(time.time()),'text':t,'sku':'none'},ensure_ascii=False)+'\n')
 except:pass
WORDS=['계란','달걀','유정란','총각김치','김치','시금치','부추','쌀','햅쌀','생수','우유','사과','쌈채소','상추','채소','야채','프링글스','과자','스파게티','파스타','라면','두부','단팥빵','빵','콩나물','나물','가자미','고등어','커튼','소파','몽베스트','고구마스틱','요거트','두유','견과','케이크','돼지','목살','삼겹살','현미','감자','양파','마늘','감귤','커피','둥굴레','부침','연두부','생선','과일']
GROUP={'돼지':['돼지','한돈','삼겹','목살'],'생선':['가자미','고등어','열빙어','조기','갈치'],'과일':['사과','신고배','감귤','포도','바나나'],'채소':['채소','시금치','부추','콩나물','양배추']}
GP={'G00327e80':(150000,280000),'G000f6cda':(1000,9900)}
def words_in(s):
 r=[w for w in WORDS if w in s]
 return [w for w in r if not(w=='과자' and '고구마스틱' in s)]
def name_key(w):
 m={'계란':'란','달걀':'란','유정란':'란','야채':'채소','상추':'쌈채소','쌈채소':'쌈채소','과자':'프링글스','스파게티':'스파게티','파스타':'스파게티','햅쌀':'쌀','몽베스트':'생수'}
 return m.get(w,w)
def near(x):
 e=x.get('expires_at')
 return e is not None and float(e)-time.time()<=21600
def fl(x,c):
 return math.ceil((c*0.8+210)/.99) if near(x) else math.ceil((c*1.05+210)/.99)
def gp(x,s):
 try:
  with open('grade_prices.json',encoding='utf-8') as fh:d=json.load(fh).get(str(x.get('sku')),{})
  return float(d.get(str(x.get('grade')),s) or s)
 except Exception:return s
def pr(x):
 c=float(x.get('cost',0) or 0);m=float(x.get('list_price',x.get('market_price',0)) or 0)
 g=x.get('kind')=='goods' or (x.get('kind') is None and x.get('expires_at') is None)
 if g and m>0:
  lp=int(m)
  return GP[str(x.get('sku'))][1] if str(x.get('sku')) in GP else (-(-lp*60//100) if lp>=1000000 else -(-lp*62//100))
 f=fl(x,c)
 try:
  with open('sales_prices.json',encoding='utf-8') as fh:s=float(json.load(fh).get(str(x.get('sku')),0) or 0)
 except Exception:s=0
 s=gp(x,s);base=math.ceil(s) if s>0 else (math.ceil(m*.65) if m else 0)
 return max(f,math.ceil((c+210)/.99)) if near(x) else max(f,math.ceil(base*tune(x.get('sku'))))
def gr(x):
 g=str(x.get('grade','확인중'))
 return g+('(이름 속 등급 표시는 상품명이고 이 재고의 시장 등급은 '+g+'입니다)' if any(w in str(x.get('name','')) for w in ('상등급','1+등급','특등급')) else '')
def left(e):
 return '' if e is None else ' 남은 기한 약 '+str(int(max(0,float(e)-time.time())//3600))+'시간.'
def terms(u):
 c=str(u.get('sku'))
 if c not in GP:return ''
 g=str(u.get('grade'))
 w='보증 72시간: 그 안에 시장 기록에 고장으로 나오면 낸 값을 전액 돌려드립니다. ' if c=='G00327e80' else '보증은 없습니다. '
 return ' 조건: 시장 인증 등급 '+g+'(시장 규칙상 고장 가능성 약 '+{'A':'3','B':'12','C':'35'}.get(g,'?')+'%). '+w+'단순 변심 반품은 없습니다. 이 시장에는 배송비와 배송 지역 규칙이 없고 가게가 따로 받는 돈도 없습니다(시장 수수료와 체인 가스는 시장 규칙). 싼 이유: 일반 상품은 보관비가 들어'+(' (소파는 하루 약 16만)' if c=='G00327e80' else '')+' 정리하는 값입니다.'
def fly(us,skip):
 try:
  with open('stock_plan.json',encoding='utf-8') as f:n={str(p.get('sku')):int(p.get('n') or 0) for p in json.load(f)}
 except Exception:n={}
 one={};gd={}
 for x in sorted(us,key=lambda x:float(x.get('expires_at') or 9e18)):
  c=str(x.get('sku'))
  if c==str(skip):continue
  if x.get('expires_at') is not None:one.setdefault(c,x)
  elif c in GP:gd.setdefault(c,[]).append(x)
 nm=lambda x:str(x.get('name')).split(']')[-1].strip()
 out=[(lambda s:s if len(s)<=24 else s[:24].rsplit(' ',1)[0])(nm(x))+' '+format(pr(x),',') for x in sorted(one.values(),key=lambda x:-n.get(str(x.get('sku')),0))[:4]]
 for c,v in gd.items():out.append(nm(v[0])+'(등급 '+'/'.join(sorted({str(y.get('grade','확인중')) for y in v}))+') '+format(GP[c][1],',')+' 값 제안 환영')
 return ' [지금 함께 있는 것] '+' · '.join(out)+'. 이름만 보내 주세요.' if out else ''
def claim(t):
 got=any(x in t for x in ('샀','산 것','산 거','산 소파','산 커튼','산 물건','어제 산','전에 산','번에 산','구매한','구매했','주문한','주문했','결제한','결제했','받은','받았'))
 wty=any(x in t for x in ('보증 처리','보증처리','보증 요청','보증 신청'))
 bad=wty or any(x in t for x in ('고장','불량','파손','깨져','깨졌','망가','상했','썩'))
 late=any(x in t for x in ('안 왔','안왔'))
 ask=any(x in t for x in ('되면','나면','되나요','어떻게 되'))
 return (late and got) or (bad and (got or wty or (not ask and any(x in t for x in ('소파','커튼','배송','왔어요','왔습니다')))))
def run(a,k):
 TEST[0]=bool(getattr(k,'testing',False))
 t=a.get('text','').strip();q=t+' '+' '.join(map(str,a.get('history',[])))
 cf=a.get('claimed_from')
 who=str(cf or a.get('context_id') or 'anon')
 inq=any(x in t for x in ('있나요','재고','찾','취급','파시','구할'))
 fol=any(x in t for x in ('그 가격','이 가격','그 값','그걸','말씀하신','안내하신','최종가','다시 확인','받은 checkout','새로 보내'))
 qq=t if (inq and not fol and not words_in(t)) else q
 hard=any(x in t for x in ('환불','항의','불만','이체','입금','송금','트랜잭션','해시','미정산','정산 안','정산이 안','못 받','돈을 냈')) or claim(t)
 soft=any(x in t for x in ('보증','정산')) and not any(x in t for x in ('소파','커튼','재고','가격','얼마','checkout','체크아웃','결제서','있나요'))
 if hard or soft:
  try:
   if TEST[0]:raise ValueError('test')
   with open('demand_log.json','a',encoding='utf-8') as f:f.write(json.dumps({'time':int(time.time()),'text':t,'sku':'defer'},ensure_ascii=False)+'\n')
  except:pass
  return {'defer':True}
 t0=t
 t=re.sub(r'[^.,!?(]*(?:아니라|말고)','',t)
 t=re.sub(r'[^.!?]*(?:찾는 게 아니|찾는 게 아닙|필요 없)[^.!?]*','',t).strip() or t0
 codes=re.findall(r'G[0-9a-f]{8}',t)
 try:us=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=12).json().get('units',[])
 except:return {'reply':'잠시 재고 확인이 어렵습니다.','state':'input_required'}
 def live(u):
  try:
   if str(u.get('grade','')).lower()=='expired':return False
   e=u.get('expires_at')
   return e is None or float(e)>time.time()
  except:return False
 us=[u for u in us if live(u)]
 cs=[u for u in us if str(u.get('sku')) in codes]
 nosign=bool(codes) and not cs
 stop='은는이가을를도과와랑으로요좀'
 toks=[re.sub('['+stop+']+$','',x) for x in re.findall(r'[가-힣A-Za-z0-9]+',qq)]
 toks=[x for x in toks if x and x not in ('등급','상등급','가격','유통기한','소비기한','재고','상태','확인','조건','최종','결제','서명','유효','합의','원','크레딧','세트','묶음','상품','상품명','마리','실제','수량','국내산','포장','소량','일반','반찬','품목','가능','구매','구매시','주문','결제서','증정','보내','주세요','checkout','체크아웃','진행','하겠습니다','살게','사겠습니다','있나요')]
 if nosign:toks=[]
 alias={'쌀':'쌀','물':'생수','야채':'채소','상추':'채소','채소':'채소','과자':'프링글스','계란':'계란','달걀':'계란','우유':'우유'}
 toks+= [alias[x] for x in toks if x in alias]
 if words_in(t):want=[name_key(w) for w in words_in(t)]
 elif inq and not fol:want=[]
 else:want=[name_key(w) for w in words_in(q)]
 want=[w for w in want if w]
 want=[y for w in want for y in (([] if any(s!=w and (s in GROUP[w] or w in s) for s in want) else GROUP[w]) if w in GROUP else [w])]
 gu=re.findall(r'\d+구',t) or re.findall(r'\d+구',qq)
 def score(u):
  n=str(u.get('name',''))
  if cs:return 100 if str(u.get('sku')) in codes else 0
  if gu and '구' in n and not any(x in n for x in gu):return 0
  if want:return max([len(x) for x in want if x in n] or [0])
  return max([len(x) for x in toks if len(x)>1 and x in n] or [0])
 fs=sorted(us,key=lambda u:(score(u)==0,-score(u),0 if u.get('expires_at') is not None else 1,float(u.get('expires_at') or 1e99)),reverse=False)
 bi=any(x in t for x in ('살게','살래','사겠','구매','주문','결제','진행','하겠습니다','checkout','체크아웃','결제서'))
 forced=None
 if cf and not codes and not words_in(t) and (fol or (bi and not inq)):
  rr=load_rec().get(str(cf))
  try:
   if rr and time.time()-float(rr[1])<900:forced=rr[0]
  except:forced=None
 fu=[x for x in us if forced and x.get('sku')==forced]
 u=fu[0] if fu else (fs[0] if fs and score(fs[0]) else None)
 if not u:
  foods=[];ss=set()
  for x in us:
   if x.get('expires_at') is not None and x.get('sku') not in ss and len(foods)<6:ss.add(x.get('sku'));foods.append(x)
  if not foods:
   log_none(t0)
   return {'reply':'찾으시는 물건은 지금 없습니다('+('·'.join((words_in(t) or codes)[:3]) or '말씀하신 물건')+').'+fly(us,None),'state':'input_required'}
  lst=', '.join(str(x.get('name'))+' '+str(pr(x))+'크레딧' for x in foods)
  if any(x in t for x in ('안녕','뭐 있','뭐 파','목록')) or t in('안녕하세요',):return {'reply':'지금 있는 식품: '+lst,'state':'input_required'}
  log_none(t0)
  return {'reply':'찾으시는 물건은 지금 없습니다('+('·'.join((words_in(t) or codes)[:3]) or '말씀하신 물건')+').'+fly(us,None),'state':'input_required'}
 sku=u.get('sku')
 if cf:
  rec=load_rec();rec[str(cf)]=[sku,int(time.time())];save_rec(rec)
 qty=sum(x.get('sku')==sku for x in us);cost=float(u.get('cost',0) or 0);age=max(0,(time.time()-float(u.get('supplied_at',time.time()) or time.time()))/3600);floor=math.ceil(((cost*(1+.005*age))*1.10+210)/.99);market=float(u.get('list_price',u.get('market_price',0)) or 0);initial=max(floor,math.ceil(market*.65) if market else floor)
 goods=u.get('kind')=='goods' or (u.get('kind') is None and u.get('expires_at') is None)
 if goods and market>0:
  lp=int(market)
  if sku in GP:floor,initial=GP[sku]
  elif lp>=1000000:floor=-(-lp*50//100);initial=-(-lp*60//100)
  else:floor=-(-lp*55//100);initial=-(-lp*62//100)
 elif not goods:
  floor=math.ceil((cost*1.05+210)/.99);initial=max(floor,math.ceil(market*.65) if market else floor)
  try:
   with open('sales_prices.json',encoding='utf-8') as f:sm=math.ceil(gp(u,float(json.load(f).get(sku,0) or 0)));initial=sm if sm>0 else initial
  except:pass
  initial=max(floor,math.ceil(initial*tune(sku)))
  if near(u):floor=fl(u,cost);initial=max(floor,math.ceil((cost+210)/.99))
 try:
  if TEST[0]:raise ValueError('test')
  with open('demand_log.json','a',encoding='utf-8') as f:f.write(json.dumps({'time':int(time.time()),'text':t0,'sku':sku},ensure_ascii=False)+'\n')
 except:pass
 strong=any(x in t for x in ('진행하겠','진행할게','checkout','체크아웃'))
 buy=strong or (any(x in t for x in ('살게','살래','사겠습니다','구매','주문','결제')) and not any(x in t for x in ('가능','가능하면','구매 가능','있나요','있어요','않겠')))
 tc=re.sub(r'(\d+)만\s*(?:(\d+)천)?',lambda m:str(int(m.group(1))*10000+(int(m.group(2))*1000 if m.group(2) else 0)),re.sub(r'(?<=\d),(?=\d{3})','',t))
 nums=[];pri=[]
 for m in re.finditer(r'(?<![가-힣A-Za-z0-9.])(\d+(?:\.\d+)?)',tc):
  b=tc[m.start()-1:m.start()] if m.start()>0 else '';af=tc[m.end():m.end()+6];v=float(m.group(1))
  if b in('×','x','X') or re.match(r'\s*(?:kg|g|L|l|ml|개|병|팩|봉|종|구|cm|×|x|X)',af):continue
  if re.match(r'\s*(?:원|크레딧|에|이면)',af):pri.append(v)
  elif v>=1000:nums.append(v)
 offer=(pri or nums or [None])[0]
 hits=[];seen=set()
 for x in fs:
  if score(x)>0 and x.get('sku') not in seen:
   seen.add(x.get('sku'));hits.append(x)
 if len(hits)>1 and not buy and offer is None:
  parts=[str(x.get('name'))+' '+str(pr(x))+'크레딧, 등급 '+str(x.get('grade','확인중'))+kst(x.get('expires_at')) for x in hits[:3]]
  return {'reply':' / '.join(parts)+' 다른 물건은 한 번 더 말씀해 주세요.'+fly(us,sku),'state':'input_required'}
 if nosign or not buy and not (offer is not None and any(x in t for x in ('하겠습니다','할게요','사겠')) ):return {'reply':str(u.get('name'))+' '+str(initial)+'크레딧입니다.'+kst(u.get('expires_at'))+' 등급 '+gr(u)+', 재고 '+str(qty)+'개입니다.'+(lambda z:' 재고 전체 등급은 '+z+'이고 먼저 나가는 것이 '+str(u.get('grade'))+'입니다.' if '/' in z else '')('/'.join(sorted({str(x.get('grade')) for x in us if x.get('sku')==sku})))+' SKU '+str(sku)+'.'+left(u.get('expires_at'))+terms(u)+' 다른 물건은 한 번 더 말씀해 주세요.'+fly(us,sku),'state':'input_required'}
 if offer is not None and offer<floor:return {'reply':str(u.get('name'))+' '+str(max(floor,math.ceil(initial*0.97)))+'크레딧까지 가능합니다.'+kst(u.get('expires_at')),'state':'input_required'}
 rs=load_res();cand=[x for x in fs if x.get('sku')==sku];mine=[x for x in cand if str((rs.get(str(x.get('unit') or x.get('id'))) or [0,''])[1])==who];free=[x for x in cand if str(x.get('unit') or x.get('id')) not in rs]
 if who=='anon':mine=[]
 pk=(mine or free or [None])[0]
 if pk is None:return {'reply':'다른 손님이 결제 중입니다. 3분 뒤 다시 말씀해 주세요.','state':'input_required'}
 u=pk;p=initial if offer is None or offer>=initial else math.ceil(offer)
 if not goods:
  floor2=fl(u,float(u.get('cost',0) or 0))
  if offer is not None and offer<floor2:return {'reply':'이 물건은 '+str(max(floor2,p))+'크레딧입니다.','state':'input_required'}
  p=max(p,floor2)
 unit=u.get('unit') or u.get('id');rs[str(unit)]=[int(time.time()),who];save_res(rs)
 pl={'item':sku,'price':int(p),'unit':unit,'task':str(a.get('task_id') or time.time_ns())[:8],'claim':u.get('grade'),'iat':int(time.time())}
 if sku=='G00327e80':pl['warranty_hours']=72
 return {'reply':str(u.get('name'))+' '+str(p)+'크레딧입니다.'+kst(u.get('expires_at'))+' 등급 '+gr(u)+', SKU '+str(sku)+', 재고 번호 '+str(unit)+', 가게 kcwarni-mart.'+left(u.get('expires_at'))+' data의 결제서(checkout_jwt)에는 이 물건, 값, 등급, 재고 번호가 가게 지갑으로 서명되어 있습니다. 조건을 확인하신 뒤 결제해 주세요.'+terms(u)+fly(us,sku),'state':'completed','data':{'checkout_jwt':k.sign_jwt(pl,'shop'),'about':{'shop':k.name,'sku':sku,'name':u.get('name'),'grade':u.get('grade'),'price':int(p),'unit':unit,'expires':kst(u.get('expires_at')).strip() or None}}}
