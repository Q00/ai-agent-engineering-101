import httpx,json,re,time

def p(x,*ks,d=None):
 if isinstance(x,dict):
  for z in ks:
   if x.get(z) is not None:return x[z]
 return d

def run(a,k):
 t=str(a.get('text',''))
 if any(x in t for x in ('흥정','할인','깎아','비싸')): return {'defer':True}
 try:
  q=json.load(open('prices.json',encoding='utf-8')); rows=q.get('prices',[]) if isinstance(q,dict) else q
 except: rows=[]
 if isinstance(rows,dict): rows=list(rows.values())
 prices={(str(p(x,'sku')),str(p(x,'등급','grade','claim')).upper()):int(p(x,'가격','price')) for x in rows if p(x,'sku') is not None and p(x,'등급','grade','claim') is not None and p(x,'가격','price') is not None}
 if k.testing:
  inv=[{'unit':'u1','sku':'E','name':'신선 계란 10구','grade':'C','cert':'C'},{'unit':'u2','sku':'W','name':'몽베스트 생수 2L','grade':'B','cert':'B'},{'unit':'u3','sku':'A','name':'부사 사과 5kg','grade':'C','cert':'C'}]; prices.update({('E','C'):100,('W','B'):200,('A','C'):300})
 else:
  try:
   r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15); d=r.json() if r.status_code<400 else {}; inv=p(d,'units','inventory','items',d=[]); inv=inv if isinstance(inv,list) else []
  except: inv=[]
 try:o=json.load(open('reservations.json',encoding='utf-8'))
 except:o={}
 if isinstance(o,list):o={str(x.get('unit')):x for x in o}
 now=int(time.time()); active={u:z for u,z in o.items() if isinstance(z,dict) and now-int(p(z,'ts','created_at',d=0))<600}
 words=[]
 for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',t):
  w=re.sub(r'(은|는|이|가|을|를|의|도|만|요|에|로|으로)$','',w)
  if w not in ('얼마','가격','재고','있나요','있어요','주세요','한팩','한개','팩','개','살게요','구매','주문'): words.append(w)
 m=re.search(r'(?:등급|급)\s*([ABC])|([ABC])\s*(?:등급|급)|([ABC])등',t,re.I); grade=next((x.upper() for x in (m.groups() if m else []) if x),None)
 ms=[u for u in inv if any(w in str(p(u,'name',d='')) for w in words) and (not grade or str(p(u,'grade','등급','claim',d='')).upper()==grade)]
 av=[u for u in ms if str(p(u,'unit','id',d='')) not in active]
 if not av:
  z=[]
  for u in ms:
   g=str(p(u,'grade','등급','claim',d='')).upper(); v=prices.get((str(p(u,'sku')),g))
   if v is not None:z.append(f"{p(u,'name',d='상품')} {g}등급 {v} credits")
  return {'reply':('현재 가격은 '+'; '.join(z)+'입니다.') if z else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
 u=av[0]; sku=str(p(u,'sku')); g=str(p(u,'grade','등급','claim',d='')).upper(); price=prices.get((sku,g)); name=str(p(u,'name',d='상품'))
 if price is None:return {'reply':'해당 등급 가격을 아직 확인 중입니다.','state':'input_required'}
 if not re.search(r'주문|구매|살게|사고 싶|구입|예약|살래|사겠습니다',t):return {'reply':f'{name} {g}등급 가격은 {price} credits입니다. 주문하시려면 구매 의사를 말씀해 주세요.','state':'input_required'}
 uid=str(p(u,'unit','id')); active[uid]={'ts':now,'sku':sku}
 if not k.testing:json.dump(active,open('reservations.json','w',encoding='utf-8'),ensure_ascii=False)
 j=k.sign_jwt({'id':sku+str(now*1000),'shop':k.name,'shop_url':k.shop_url,'item':sku,'price':price,'task':a.get('task_id','a2a'),'currency':'credits','iat':now,'unit':uid,'warranty_hours':0,'claim':g,'cert':p(u,'cert',d='')},'shop')
 return {'reply':f'{name} {g}등급 가격은 {price} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':j,'sku':sku,'price':price,'item':name,'claim':g,'unit':uid,'cert':p(u,'cert',d='')},'state':'completed'}