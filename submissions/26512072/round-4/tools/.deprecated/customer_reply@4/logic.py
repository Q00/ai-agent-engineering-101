import httpx,re,time,uuid,math

def run(args,kit):
 text=str(args.get('text') or ''); low=text.lower()
 if any(x in low for x in ['환불','불량','고장','문제','취소','refund','complaint']): return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']; assert isinstance(units,list)
 except Exception: return {'defer':True}
 if not units: return {'reply':'TrueGrade Market(bjeon01)입니다. 현재 재고가 없습니다.','state':'input_required'}
 def price(u):
  cost=int(u['cost']); listed=int(u['list_price']); target=round(listed*.68); return max(target,math.ceil((cost+211)/.99))
 def matches(t):
  t=t.lower(); out=[]
  for u in units:
   sku=str(u.get('sku','')).lower(); name=str(u.get('name','')).lower(); keys=[sku]+[k for k in re.findall(r'[가-힣a-z0-9]+',name) if len(k)>=3 and not k.isdigit()]
   if any(k and k in t for k in keys): out.append(u)
  return out
 found=matches(text)
 if not found and any(w in low for w in ['구매','주문','살게','사겠습니다','결제','buy','order','checkout','네','좋아요']):
  for h in reversed(args.get('history') or []):
   found=matches(str(h))
   if found: break
 if len({u.get('sku') for u in found})!=1:
  if found: return {'defer':True}
  names=[]
  for u in units:
   line=f'{u.get("name")} ({price(u)} credits, {u.get("grade")}등급)'
   if line not in names: names.append(line)
  return {'reply':'TrueGrade Market(bjeon01)입니다. 찾으시는 상품명이나 SKU를 알려 주세요. 현재 재고: '+'; '.join(names),'state':'input_required'}
 u=sorted(found,key=price)[0]; p=price(u); cost=int(u['cost']); m=re.search(r'(?<![\w])([0-9][0-9,]{2,})\s*(?:원|크레딧|credits)',text,re.I)
 if m:
  offer=int(m.group(1).replace(',',''))
  if offer<=p and offer>cost+offer//100+210: p=offer
  elif offer<p: return {'reply':f'TrueGrade Market(bjeon01)입니다. 제안하신 가격은 어렵습니다. {u["name"]}은 {p} credits, {u.get("grade")}등급입니다.','state':'input_required'}
 grade=u.get('grade'); count=sum(1 for x in units if x.get('sku')==u.get('sku') and x.get('grade')==grade and price(x)==price(u)); expiry=u.get('expires_at') or u.get('expiry')
 base=f'TrueGrade Market(bjeon01)입니다. {u.get("name")}, {grade or "등급 확인 불가"}등급 {count}개, 개당 {p} credits입니다.'+(f' 유통기한: {expiry}.' if expiry else '')+' 별도 보증은 없습니다.'
 if not any(w in low for w in ['구매','주문','살게','사겠습니다','결제','buy','order','checkout']): return {'reply':base+' 구매하실 경우 말씀해 주세요.','state':'input_required'}
 if re.search(r'\d+\s*(?:개|개씩|개를|개입)',text): return {'defer':True}
 uid=uuid.uuid4().hex; payload={'id':'checkout-'+uid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':'customer-'+uid,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'warranty_hours':0}
 if grade in ('A','B','C'): payload['claim']=grade
 return {'reply':base+' 해당 1개 결제서입니다. 결제 전 재고가 바뀔 수 있습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}
