import httpx,json,re,time,math

def run(a,k):
 t=str(a.get('text','')).strip()
 if any(x in t for x in ('흥정','할인','깎아','비싸','소비기한','유통기한','언제까지','복합','그리고')): return {'defer':True}
 if k.testing:
  inv=[{'unit':'u1','sku':'Gab7c8b3d','name':'신선 계란 10구','cost':1000,'grade':'C','expires_at':9999999999,'cert':'cert1'},{'unit':'u2','sku':'W123','name':'몽베스트 생수 2L','cost':1200,'grade':'B','expires_at':9999999999,'cert':'cert2'},{'unit':'u3','sku':'A123','name':'부사 사과 5kg','cost':1300,'grade':'C','expires_at':9999999999,'cert':'cert3'}]
  rows=[{'sku':'Gab7c8b3d','등급':'C','가격':1700},{'sku':'W123','등급':'B','가격':1900},{'sku':'A123','등급':'C','가격':8390}]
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
 words=[re.sub(r'(으로|은|는|이|가|을|를|의|도|만|요|에|로)$','',w) for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',t)]
 words=[w for w in words if w not in ('얼마','가격','재고','있나요','있어요','주세요','한팩','한개','살게요','구매','주문','어떻게','결제','안내','보내','확정입니다','조건')]
 gm=re.search(r'(?:등급|급)\s*([ABC])|([ABC])\s*(?:등급|급)',t,re.I); grade=next((x.upper() for x in (gm.groups() if gm else []) if x),None)
 nums=re.findall(r'(?<!\d)(\d[\d,]{2,})(?:\s*원|\s*credits?)?',t,re.I); wanted={int(x.replace(',','')) for x in nums}
 hist=a.get('history') or []
 if not words and hist:
  for h in reversed(hist):
   if isinstance(h,dict) and str(h.get('role',h.get('from',''))).lower() in ('you','user','customer'):
    words += re.findall(r'[가-힣A-Za-z0-9]{2,}',str(h.get('text',h.get('content','')))); break
 def price(u):
  for x in rows:
   if str(x.get('sku'))==str(u.get('sku')) and str(x.get('등급','')).upper()==str(u.get('grade','')).upper(): return int(x.get('가격'))
  return math.ceil((float(u.get('cost',0))+510)/.99)
 def hit(u): return str(u.get('sku','')).lower() in t.lower() or any(w in str(u.get('name','')) for w in words)
 ms=[u for u in inv if hit(u) and (not grade or str(u.get('grade','')).upper()==grade) and (not isinstance(u.get('expires_at'),(int,float)) or u['expires_at']>now)]
 if not ms and wanted: ms=[u for u in inv if price(u) in wanted and (not grade or str(u.get('grade','')).upper()==grade) and (not isinstance(u.get('expires_at'),(int,float)) or u['expires_at']>now)]
 if not ms:return {'reply':'현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
 if len({str(u.get('sku')) for u in ms})!=1:return {'defer':True}
 u=ms[0]; v=price(u)
 explicit=bool(re.search(r'(구매|주문|구입).*(확정|할게|하겠|싶|주세요)|살게요|사겠습니다|살래|결제 안내 보내|조건으로 살',t))
 if not explicit:return {'reply':f"현재 가격은 {u.get('name','상품')} {str(u.get('grade','')).upper()}등급 {v} credits입니다.",'state':'input_required'}
 av=[x for x in ms if str(x.get('unit')) not in active]
 if not av:return {'reply':'요청하신 상품은 현재 모두 예약 중입니다.','state':'input_required'}
 u=av[0]; uid=str(u.get('unit')); active[uid]={'ts':now,'sku':u.get('sku')}
 if not k.testing: json.dump(active,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 j=k.sign_jwt({'id':str(u.get('sku'))+str(now*1000),'shop':k.name,'shop_url':k.shop_url,'item':u.get('sku'),'price':v,'task':a.get('task_id','a2a'),'currency':'credits','iat':now,'unit':uid,'warranty_hours':0,'claim':str(u.get('grade','')).upper(),'cert':u.get('cert','')},'shop')
 return {'reply':f"{u.get('name','상품')} {str(u.get('grade','')).upper()}등급 가격은 {v} credits입니다. checkout을 발급했습니다.",'data':{'checkout_jwt':j,'sku':u.get('sku'),'price':v,'item':u.get('name'),'claim':u.get('grade'),'unit':uid,'cert':u.get('cert')},'state':'completed'}