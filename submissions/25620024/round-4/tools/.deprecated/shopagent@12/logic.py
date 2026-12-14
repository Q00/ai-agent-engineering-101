import json,re,time,os,math,httpx

def get(url,h):
 try:
  r=httpx.get(url,headers=h,timeout=8); return r.json()
 except Exception:return {}
def rows(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('inventory','items','units','body','records'): 
   if k in x:return rows(x[k])
  return [x]
 return []
def run(args,kit):
 text=str(args.get('text','')); low=text.lower()
 if any(w in text for w in ('불만','환불','못 받','받지 못','미수령')): return {'defer':True}
 os.makedirs('data',exist_ok=True)
 card={'name':'아마-ZONE','description':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','slogan':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','skills':[{'name':'상품 문의·구매','description':'재고, 등급, 유통기한, 가격 안내와 구매 예약'},{'name':'구매 후 문의','description':'구매 후 확인은 점장에게 연결'}],'specialties':['나물','장류','반찬','김치','곡물','계란','과일']}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
 h={'authorization':'Bearer '+kit.token('shop')}; inv=rows(get(kit.market.rstrip('/')+'/api/inventory',h))
 words=[w for w in re.findall(r'[가-힣A-Za-z0-9·]+',text) if len(w)>1 and w not in {'추천','상품','가격','얼마','주세요','사고','싶어요','구매','예산','한도','있는','있나요','팔아요','파나요'}]
 cand=[u for u in inv if any(w in ' '.join(str(u.get(k,'')) for k in ('name','product_name','sku','category','item')) for w in words)] or inv
 budget=300000; m=re.search(r'(?:예산|한도)\s*([\d,]+)\s*(만원|만|천원|천)?',text)
 if m: budget=int(m.group(1).replace(',',''))*({'만원':10000,'만':10000,'천원':1000,'천':1000}.get(m.group(2),1))
 now=int(time.time()); chosen=None
 for u in cand:
  try:
   cost=int(float(u.get('cost',u.get('unit_cost',0)))); base=int(float(u.get('list_price',u.get('price',0))))
  except: continue
  grade=str(u.get('grade','')).upper(); price=max(base,cost+math.ceil(cost*.05)+1)
  exp=u.get('expires_at'); valid=True
  if exp:
   try: valid=float(exp)>now
   except: pass
  if valid and grade in ('A','B') and price<=budget: chosen=(u,price); break
 if not chosen:
  return {'reply':'현재 조건에 맞는 A·B등급 상품을 확인하지 못했습니다. 모르는 정보는 추정하지 않겠습니다.','state':'input_required'}
 u,p=chosen; sku=str(u.get('sku',u.get('item',u.get('id','')))); name=u.get('name',u.get('product_name',sku)); grade=str(u.get('grade','확인 필요')); exp=u.get('expires_at','확인 필요'); quote_id='q-'+str(now)+'-'+sku
 rec={'type':'quote','quote_id':quote_id,'sku':sku,'price':int(p),'grade':grade,'expires_at':now+300,'created_at':now}
 with open('data/book.jsonl','a',encoding='utf-8') as f: f.write(json.dumps(rec,ensure_ascii=False)+'\n'); f.write(json.dumps({'type':'reservation','quote_id':quote_id,'sku':sku,'reserved_until':now+300},ensure_ascii=False)+'\n')
 jwt=kit.sign_jwt({'shop':kit.shop_url,'item':sku,'price':int(p),'claim':grade,'quote_id':quote_id,'expires_at':now+300},'shop')
 return {'reply':f'{name} · {grade}등급 · 가격 {int(p)}크레딧입니다. 5분간 이 재고 단위를 예약했습니다.','data':{'checkout_jwt':jwt,'quote_id':quote_id,'item':sku,'price':int(p),'claim':grade,'expires_at':now+300},'state':'completed'}