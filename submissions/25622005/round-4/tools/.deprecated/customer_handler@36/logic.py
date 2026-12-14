import httpx,json,re,time,math,datetime

def fmt_exp(ts,now):
 if not isinstance(ts,(int,float)) or ts<=0: return '확인 불가'
 dt=datetime.datetime.fromtimestamp(ts,datetime.timezone(datetime.timedelta(hours=9)))
 hrs=max(0,int((ts-now)//3600))
 return f"{dt.strftime('%Y-%m-%d %H:%M KST')} (약 {hrs}시간 남음)"

def run(a,k):
 t=str(a.get('text','')).strip()
 if any(x in t for x in ('흥정','할인','깎아','비싸','복합')): return {'defer':True}
 if k.testing:
  inv=[{'unit':'u1','sku':'Gab7c8b3d','name':'신선 계란 20구','cost':6000,'grade':'B','expires_at':1800000000,'cert':'cert1'},{'unit':'u1b','sku':'Gab7c8b3d','name':'신선 계란 20구','cost':5500,'grade':'B','expires_at':1800010000,'cert':'cert1b'},{'unit':'u2','sku':'W123','name':'몽베스트 생수 2L','cost':1200,'grade':'B','expires_at':1800000000,'cert':'cert2'},{'unit':'u3','sku':'A123','name':'부사 사과 5kg','cost':1300,'grade':'C','expires_at':1800000000,'cert':'cert3'},{'unit':'u4','sku':'S123','name':'국내산 시금치 1kg','cost':5000,'grade':'A','expires_at':1800000000,'cert':'cert4'}]
  rows=[{'unit':'u1','sku':'Gab7c8b3d','등급':'B','가격':9767},{'unit':'u1b','sku':'Gab7c8b3d','등급':'B','가격':7835},{'unit':'u2','sku':'W123','등급':'B','가격':1900},{'unit':'u3','sku':'A123','등급':'C','가격':8390},{'unit':'u4','sku':'S123','등급':'A','가격':7913}]
 else:
  try:
   q=json.load(open('prices.json',encoding='utf8')); rows=q.get('prices',[]) if isinstance(q,dict) else q
   r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15); r.raise_for_status(); inv=r.json().get('units',[])
  except Exception:return {'defer':True}
 now=int(time.time())
 try:
  q=json.load(open('reservations.json',encoding='utf8')); q=q if isinstance(q,dict) else {str(x.get('unit')):x for x in q}
 except Exception:q={}
 active={u:v for u,v in q.items() if isinstance(v,dict) and now-int(v.get('ts',0))<600}
 stop={'얼마','가격','재고','있나요','있어요','주세요','한팩','한개','살게요','구매','주문','어떻게','결제','결제서','체크아웃','주문서','안내','보내','보내주세요','확정입니다','조건','그걸로','소비기한','유통기한','정확한','지금','가능한','서명','확인','부탁','부탁드려요','알려주세요','등급','아까','말씀드린'}
 def toks(s): return [re.sub(r'(으로|은|는|이|가|을|를|의|도|만|요|에|로)$','',w) for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',s) if w not in stop]
 words=toks(t); hist=a.get('history') or []
 prev=[]
 for h in reversed(hist):
  if isinstance(h,dict) and 'you' in h: prev=toks(str(h['you'])); break
 gm=re.search(r'(?:등급|급)\s*([ABC])|([ABC])\s*(?:등급|급)',t,re.I); grade=next((x.upper() for x in (gm.groups() if gm else []) if x),None)
 wanted={int(x.replace(',','')) for x in re.findall(r'(?<!\d)(\d[\d,]{2,})(?:\s*원|\s*credits?)?',t,re.I)}
 def price(u):
  uid=str(u.get('unit',''))
  for x in rows:
   if uid and str(x.get('unit',''))==uid and x.get('가격') is not None: return int(x.get('가격'))
  for x in rows:
   if str(x.get('sku'))==str(u.get('sku')) and str(x.get('등급','')).upper()==str(u.get('grade','')).upper() and x.get('가격') is not None: return int(x.get('가격'))
  return math.ceil((float(u.get('cost',0))+510)/.99)
 def ok(u): return (not grade or str(u.get('grade','')).upper()==grade) and (not isinstance(u.get('expires_at'),(int,float)) or u['expires_at']>now)
 def match(ws): return [u for u in inv if ok(u) and (str(u.get('sku','')).lower() in t.lower() or any(w and len(w)>=2 and w in str(u.get('name','')) for w in ws))]
 ms=match(words)
 if not ms and prev: ms=match(prev)
 if not ms and wanted: ms=[u for u in inv if ok(u) and price(u) in wanted]
 if not ms:
  if not k.testing:
   try:
    um=json.load(open('unmet.json',encoding='utf8'))
    if not isinstance(um,list): um=[]
   except Exception: um=[]
   um.append({'ts':now,'text':t[:200]})
   json.dump(um[-50:],open('unmet.json','w',encoding='utf8'),ensure_ascii=False)
  return {'reply':'현재 요청하신 상품 재고가 없습니다. 다음 공급창에 들여놓겠습니다.','state':'input_required'}
 if len({str(u.get('sku')) for u in ms})!=1:return {'defer':True}
 if wanted:
  wm=[u for u in ms if price(u) in wanted]
  if wm: ms=wm
 ms.sort(key=lambda u:(price(u), -(u.get('expires_at') or 0)))
 u=ms[0]; v=price(u); exp_s=fmt_exp(u.get('expires_at'),now)
 explicit=bool(re.search(r'(구매|주문|구입).*(확정|할게|하겠|싶|주세요)|살게요|사겠습니다|살래|살까|결제 안내 보내|결제서|체크아웃|주문서|조건으로 살',t))
 if not explicit:return {'reply':f"현재 가격은 {u.get('name','상품')} {str(u.get('grade','')).upper()}등급 {v} credits이며, 소비기한은 {exp_s}입니다.",'state':'input_required'}
 av=[x for x in ms if str(x.get('unit')) not in active]
 if not av:return {'reply':'요청하신 상품은 현재 모두 예약 중입니다.','state':'input_required'}
 u=av[0]; v=price(u); uid=str(u.get('unit')); exp_s=fmt_exp(u.get('expires_at'),now); active[uid]={'ts':now,'sku':u.get('sku')}
 if not k.testing: json.dump(active,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 j=k.sign_jwt({'id':str(u.get('sku'))+str(now*1000),'shop':k.name,'shop_url':k.shop_url,'item':u.get('sku'),'price':v,'task':a.get('task_id','a2a'),'currency':'credits','iat':now,'unit':uid,'warranty_hours':0,'claim':str(u.get('grade','')).upper(),'cert':u.get('cert','')},'shop')
 return {'reply':f"{u.get('name','상품')} {str(u.get('grade','')).upper()}등급 가격은 {v} credits, 소비기한은 {exp_s}입니다. 서명된 결제서(checkout)를 발급했습니다.",'data':{'checkout_jwt':j,'sku':u.get('sku'),'price':v,'item':u.get('name'),'claim':u.get('grade'),'unit':uid,'cert':u.get('cert')},'state':'completed'}