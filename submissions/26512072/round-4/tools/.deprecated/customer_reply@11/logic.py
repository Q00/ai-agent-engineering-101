import httpx,re,time,uuid,math,datetime

def run(args,kit):
 text=str(args.get('text') or ''); low=text.lower()
 if any(x in low for x in ['환불','불량','고장','문제','취소','refund','complaint','원하지 않','원하지않','필요 없','필요없','말고','아니고','제외','싫','않습니다','않아요','안 삽니다','안 살','not want','not interested','except']): return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); raw=r.json()['units']; now=time.time()
  units=[u for u in raw if str(u.get('grade','')).lower()!='expired' and (not u.get('expires_at') or float(u['expires_at'])>now)]
 except Exception: return {'defer':True}
 def price(u): return max({'Gab7c8b3d':8090,'G02f9f99c':8390}.get(u.get('sku'),round(int(u['list_price'])*.68)),math.ceil((int(u['cost'])+211)/.99))
 def matches(t):
  t=t.lower(); out=[]
  for u in units:
   keys=[str(u.get('sku','')).lower()]+[k for k in re.findall(r'[가-힣a-z0-9]+',str(u.get('name','')).lower()) if len(k)>=3 and not k.isdigit()]
   if any(k and k in t for k in keys): out.append(u)
  return out
 found=matches(text)
 if not found and any(w in low for w in ['구매','주문','살게','사겠습니다','결제','buy','order','checkout','네','좋아요']):
  for h in reversed(args.get('history') or []):
   found=matches(str(h))
   if found: break
 explicit=re.findall(r'\b(g[0-9a-f]{8})\b',low)
 if explicit and not any(u.get('sku','').lower() in explicit for u in units): return {'reply':'TrueGrade Market(bjeon01)입니다. 요청하신 SKU는 현재 판매 가능한 재고가 없습니다. 결제서를 발급할 수 없습니다.','state':'input_required'}
 if not found:
  names=[]
  for u in units:
   line=f'{u.get("name")} ({price(u)} credits, 재고상 등급 {u.get("grade") or "미확인"})'
   if line not in names: names.append(line)
  return {'reply':'TrueGrade Market(bjeon01)입니다. 찾으시는 상품명이나 SKU를 알려 주세요. 현재 판매 가능 재고: '+'; '.join(names),'state':'input_required'}
 skus={u['sku'] for u in found}
 if len(skus)!=1: return {'defer':True}
 gm=re.search(r'\b([abc])\s*등급',text,re.I)
 if gm:
  grade=gm.group(1).upper(); found=[u for u in found if u.get('grade')==grade]
  if not found: return {'reply':f'TrueGrade Market(bjeon01)입니다. 요청하신 {grade}등급 재고는 없습니다.','state':'input_required'}
 u=sorted(found,key=lambda x:(price(x),float(x.get('expires_at') or 1e20)))[0]; p=price(u); cost=int(u['cost']); m=re.search(r'(?<![\w])([0-9][0-9,]{2,})\s*(?:원|크레딧|credits)',text,re.I)
 if m:
  offer=int(m.group(1).replace(',',''))
  if offer<=p and offer>cost+offer//100+210: p=offer
  elif offer<p: return {'reply':f'TrueGrade Market(bjeon01)입니다. 제안하신 가격은 어렵습니다. {u["name"]}은 {p} credits입니다.','state':'input_required'}
 grade=u.get('grade'); expiry=u.get('expires_at'); date=datetime.datetime.fromtimestamp(float(expiry),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S KST') if expiry else None
 base=f'TrueGrade Market(bjeon01)입니다. {u["name"]}, 재고상 {grade or "미확인"}등급, {p} credits입니다.'+(f' 이 개체의 시장 기한은 {date}입니다. 법적 소비기한 여부는 확인되지 않았습니다.' if date else ' 시장 기한은 확인되지 않았습니다.')+' 식품 공급 인증서 등급은 재고상 등급과 다를 수 있으며 별도 보증은 없습니다.'
 if not any(w in low for w in ['구매','주문','살게','사겠습니다','결제','buy','order','checkout']): return {'reply':base+' 구매하실 경우 말씀해 주세요.','state':'input_required'}
 remainder=text.replace(str(u.get('name') or ''),''); quantities=re.findall(r'(?<![\w])([0-9]+)\s*(?:개씩|개를|개)(?!입)',remainder)
 if any(int(q)!=1 for q in quantities): return {'defer':True}
 uid=uuid.uuid4().hex; payload={'id':'checkout-'+uid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':'customer-'+uid,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'warranty_hours':0}
 if grade in ('A','B','C'): payload['claim']=grade
 return {'reply':base+' 해당 개체 1개의 결제서입니다. 결제 전 재고가 바뀔 수 있으며 실제 체결은 아직 검증하지 못했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}
