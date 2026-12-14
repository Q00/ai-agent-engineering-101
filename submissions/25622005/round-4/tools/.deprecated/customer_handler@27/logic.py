import httpx,json,re,time,math

def run(a,k):
 t=str(a.get('text',''))
 if any(x in t for x in ('흥정','할인','깎아','비싸')): return {'defer':True}
 try:
  rows=json.load(open('prices.json',encoding='utf-8'))
  if isinstance(rows,dict): rows=rows.get('prices',list(rows.values()))
 except: rows=[]
 if k.testing:
  inv=[{'unit':'u1','sku':'Gab7c8b3d','name':'신선 계란 10구','cost':1000,'grade':'C','expires_at':9999999999,'cert':'cert1'},{'unit':'u2','sku':'W123','name':'몽베스트 생수 2L','cost':1200,'grade':'B','expires_at':9999999999,'cert':'cert2'},{'unit':'u3','sku':'A123','name':'부사 사과 5kg','cost':1300,'grade':'C','expires_at':9999999999,'cert':'cert3'}]
  rows=[{'sku':'Gab7c8b3d','품목':'신선 계란 10구','등급':'C','원가':1000,'가격':1700},{'sku':'W123','품목':'몽베스트 생수 2L','등급':'B','원가':1200,'가격':1900},{'sku':'A123','품목':'부사 사과 5kg','등급':'C','원가':1300,'가격':2000}]
 else:
  try:
   r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15); r.raise_for_status(); inv=r.json().get('units',[])
  except: return {'defer':True}
 now=int(time.time())
 try:
  o=json.load(open('reservations.json',encoding='utf-8')) if not k.testing else {}
  if isinstance(o,list): o={str(x.get('unit')):x for x in o}
  active={u:z for u,z in o.items() if isinstance(z,dict) and 0<=now-int(z.get('ts',z.get('created_at',0)))<600}
 except: active={}
 words=[]
 for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',t):
  w=re.sub(r'(으로|은|는|이|가|을|를|의|도|만|요|에|로)$','',w)
  if len(w)>=2 and w not in ('얼마','가격','재고','있나요','있어요','주세요','한팩','한개','살게요','구매','주문'): words.append(w)
 m=re.search(r'(?:등급|급)\s*([ABC])|([ABC])\s*(?:등급|급)|([ABC])등',t,re.I); grade=next((x.upper() for x in (m.groups() if m else []) if x),None)
 def mentions(u):
  sku=str(u.get('sku',''))
  return bool(sku and re.search(r'(?<![A-Za-z0-9])'+re.escape(sku)+r'(?![A-Za-z0-9])',t,re.I)) or any(w in str(u.get('name','')) for w in words)
 matched=[u for u in inv if isinstance(u,dict) and mentions(u) and (not grade or str(u.get('grade','')).upper()==grade) and (not u.get('expires_at') or not isinstance(u['expires_at'],(int,float)) or u['expires_at']>now)]
 if not matched:return {'reply':'현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
 def price(u):
  matches=[x for x in rows if isinstance(x,dict) and str(x.get('sku'))==str(u.get('sku')) and str(x.get('등급','')).upper()==str(u.get('grade','')).upper() and str(x.get('원가'))==str(u.get('cost')) and x.get('가격') is not None]
  floor=math.ceil((int(u.get('cost',0))+510)/.99)
  return max(floor,int(matches[0]['가격'])) if matches else floor
 av=[u for u in matched if str(u.get('unit','')) not in active]
 if not re.search(r'주문|구매|살게|사고 싶|구입|예약|살래|사겠습니다|주세요',t):
  offers=list(dict.fromkeys(f"{u.get('name','상품')} {u.get('grade','')}등급 {price(u)} credits" for u in matched))
  return {'reply':'현재 가격은 '+'; '.join(offers)+'입니다.'+(' 다만 현재 모두 예약 중입니다.' if not av else ''),'state':'input_required'}
 if not av:return {'reply':'요청하신 상품은 현재 모두 예약 중입니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
 u=av[0]; sku=str(u.get('sku')); g=str(u.get('grade','')).upper(); v=price(u); uid=str(u.get('unit')); name=str(u.get('name','상품'))
 active[uid]={'ts':now,'sku':sku}
 if not k.testing: json.dump(active,open('reservations.json','w',encoding='utf-8'),ensure_ascii=False)
 j=k.sign_jwt({'id':sku+str(now*1000),'shop':k.name,'shop_url':k.shop_url,'item':sku,'price':v,'task':a.get('task_id','a2a'),'currency':'credits','iat':now,'unit':uid,'warranty_hours':0,'claim':g,'cert':u.get('cert','')},'shop')
 return {'reply':f'{name} {g}등급 가격은 {v} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':j,'sku':sku,'price':v,'item':name,'claim':g,'unit':uid,'cert':u.get('cert','')},'state':'completed'}