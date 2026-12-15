import httpx,re,time

def run(args,kit):
 t=str(args.get('text','')); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); raw=r.json()
 def collect(x):
  if isinstance(x,list):
   z=[]
   for y in x:z+=collect(y)
   return z
  if isinstance(x,dict):
   if any(k in x for k in ('sku','item','product_sku','unit_id','unit')): return [x]
   z=[]
   for y in x.values():z+=collect(y)
   return z
  return []
 us=collect(raw)
 def g(u,*ks):
  for k in ks:
   if u.get(k) is not None:return u[k]
 def ws(s):return set(re.findall(r'[가-힣]{2,}',str(s)))
 ms=[]
 for u in us:
  sku=str(g(u,'sku','item','product_sku') or ''); n=str(g(u,'name','product_name','product','title') or ''); c=str(g(u,'category','category_name') or '')
  if (sku and sku in t) or ws(n+' '+c.split('/')[-1])&ws(t):ms.append(u)
 if not ms:
  cs=[]
  for u in us:
   c=str(g(u,'category','category_name') or '상품')
   if c not in cs:cs.append(c)
  return {'reply':'현재 보유 카테고리: '+' · '.join(cs)}
 u=ms[0]; sku=str(g(u,'sku','item','product_sku')); same=[x for x in us if str(g(x,'sku','item','product_sku'))==sku]; rank={'A+':4,'A':3,'B':2,'C':1}; same.sort(key=lambda x:rank.get(str(g(x,'grade','claim') or ''),0),reverse=True); q=same[0]
 n=str(g(u,'name','product_name','product','title') or sku); grade=str(g(q,'grade','claim') or '미상'); lp=int(g(u,'list_price','retail_price','price') or g(q,'list_price','retail_price','price') or 0); sale=max(300,int(lp*.6)); floor=max(300,int(lp*.35)); msg=f'{n} {len(same)}개 보유, 현재 {grade}등급, 마감 정리 세일 '
 agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의|진행',t,re.I))
 if not agree:return {'reply':msg+f'{sale}크레딧입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.'}
 m=re.search(r'(\d[\d,]*)\s*(?:크레딧|credits)?',t); price=max(floor,int(m.group(1).replace(',','')) if m else sale); uid=g(q,'unit_id','unit','id')
 p={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':g(q,'cert') if g(q,'cert') is not None else None,'claim':grade,'warranty_hours':72,'private':True}
 return {'reply':msg+f'{price}크레딧입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}