import httpx,json,re,time
def g(x,*ks,d=None):
 if isinstance(x,dict):
  for k in ks:
   if x.get(k) is not None:return x[k]
 return d
def run(a,k):
 t=str(a.get('text',''))
 if any(x in t for x in ('흥정','할인','깎아','비싸')): return {'defer':True}
 try:z=json.load(open('prices.json',encoding='utf8'))
 except:z=[]
 r=g(z,'prices',d=z) if isinstance(z,dict) else z
 if isinstance(r,dict):r=list(r.values())
 pm={(str(g(x,'sku',d='')),str(g(x,'등급','grade',d='')).upper()):int(g(x,'가격','price',d=0)) for x in r or [] if g(x,'sku') and g(x,'등급','grade') and g(x,'가격','price') is not None}
 if k.testing: inv=[{'unit':'u1','sku':'E','name':'신선 계란 10구','grade':'C','cert':'C'},{'unit':'u2','sku':'W','name':'몽베스트 생수 2L','grade':'B','cert':'B'},{'unit':'u3','sku':'A','name':'부사 사과 5kg','grade':'C','cert':'C'}];pm.update({('E','C'):100,('W','B'):200,('A','C'):300})
 else:
  try:inv=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15).json().get('units',[])
  except:inv=[]
 try:o=json.load(open('reservations.json',encoding='utf8'))
 except:o={}
 now=int(time.time()); active={str(u):v for u,v in o.items() if now-int(g(v,'ts','created_at',d=v if isinstance(v,(int,float)) else 0))<600}
 stop={'얼마','가격','재고','있나요','있어요','주세요','한팩','한개','팩','개','살게요','구매','주문'}
 ws=[re.sub(r'(은|는|이|가|을|를|의|도|만|요|에|로|으로)$','',x) for x in re.findall(r'[가-힣A-Za-z0-9]{2,}',t) if x not in stop]
 m=re.search(r'(?:등급|급)\s*([ABC])|\b([ABC])\s*(?:등급|급)\b|([ABC])등',t,re.I);gr=next((x.upper() for x in (m.groups() if m else []) if x),None)
 ms=[u for u in inv if any(w in str(g(u,'name',d='')) for w in ws) and (not gr or str(g(u,'grade','등급','claim',d='')).upper()==gr)]
 av=[u for u in ms if str(g(u,'unit','id',d='')) not in active]; buy=bool(re.search(r'주문|구매|살게|사고\s*싶|주세요|구입|예약|살래|사겠습니다',t))
 if not av:
  q=[f"{g(u,'name',d='상품')} {str(g(u,'grade','claim',d='')).upper()}등급 {pm.get((str(g(u,'sku',d='')),str(g(u,'grade','claim',d='')).upper()))} credits" for u in ms if pm.get((str(g(u,'sku',d='')),str(g(u,'grade','claim',d='')).upper()))]
  return {'reply':('현재 가격은 '+'; '.join(q)+'입니다.') if q else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
 u=av[0];sku=str(g(u,'sku',d=''));gr=str(g(u,'grade','claim',d='')).upper();p=pm.get((sku,gr));name=str(g(u,'name',d='상품'))
 if not buy:return {'reply':f'{name} {gr}등급 가격은 {p} credits입니다. 주문하시려면 구매 의사를 말씀해 주세요.','state':'input_required'}
 unit=str(g(u,'unit','id',d=''));active[unit]=now
 if not k.testing:json.dump(active,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 jwt=k.sign_jwt({'id':sku+str(now*1000),'shop':k.name,'shop_url':k.shop_url,'item':sku,'price':p,'task':a.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':gr,'cert':g(u,'cert',d='')},'shop')
 return {'reply':f'{name} {gr}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':name,'claim':gr,'unit':unit,'cert':g(u,'cert',d='')},'state':'completed'}