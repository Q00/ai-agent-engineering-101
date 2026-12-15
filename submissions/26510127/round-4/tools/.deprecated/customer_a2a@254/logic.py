import httpx,time,uuid,re

def run(args,kit):
 t=str(args.get('text','')); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); b=r.json()
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 def get(d,*ks):
  for x in walk(d):
   for k in ks:
    if x.get(k) is not None:return x[k]
  return None
 raw=b.get('inventory',b) if isinstance(b,dict) else b
 items=raw.get('items',raw.get('stock',[])) if isinstance(raw,dict) else raw
 if not isinstance(items,list): items=[]
 q=set(re.findall(r'[가-힣]{2,}',t)); found=[]
 for it in items:
  sku=get(it,'sku','item','product_sku'); name=str(get(it,'name','product_name','product') or ''); cat=str(get(it,'category','category_name') or '')
  if (sku and str(sku) in t) or any(x in name or x in cat for x in q): found.append(it)
 if not found:
  cats=[]
  for it in items:
   c=str(get(it,'category','category_name') or get(it,'name','product_name') or '')
   if c and c not in cats: cats.append(c)
  return {'reply':'현재 보유 카테고리: '+('、'.join(cats) if cats else '없음')}
 it=found[0]; sku=get(it,'sku','item','product_sku'); name=str(get(it,'name','product_name','product') or sku); g=str(get(it,'grade','claim') or '미확인'); lp=int(get(it,'list_price','retail_price','price') or 0); sale=max(300,int(lp*.6))
 us=it.get('units',[]) if isinstance(it,dict) else []
 if not isinstance(us,list) or not us: us=[x for x in walk(it) if isinstance(x,dict) and (x.get('unit_id') or x.get('unit'))]
 us=[u for u in us if not u.get('sold') and not u.get('sold_at')] or [it]; us.sort(key=lambda u:{'new':0,'a':1,'b':2,'c':3}.get(str(u.get('grade',g)).lower(),9)); u=us[0]; g=str(u.get('grade',g))
 reply=f'{name} {len(us)}개, 현재 등급 {g}, 마감 정리 세일 가격 {sale} credits(정가 {lp} credits 기준)입니다. 신품이어도 내부 부품에 작은 결함 가능성이 있으며, 고장 시 판매가 전액 환불합니다.'
 if not re.search(r'구매|살게|결제|checkout|체크아웃|동의|진행',t,re.I): return {'reply':reply+' 원하시면 결제 진행하겠습니다.'}
 p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit_id',u.get('id',u.get('unit'))),'cert':u.get('cert',u.get('certificate')),'claim':g,'warranty_hours':72,'private':True}
 return {'reply':reply+' checkout_jwt를 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}