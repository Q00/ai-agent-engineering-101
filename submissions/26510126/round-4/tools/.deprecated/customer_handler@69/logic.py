import json,re,time,httpx

def run(args,kit):
 text=str(args.get('text',''))
 lf='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
 try:
  c=json.load(open('card.json')); stock=c.get('stock',c)
  stock={str(k):v for k,v in stock.items()} if isinstance(stock,dict) else {}
 except Exception: stock={}
 h={'authorization':'Bearer '+kit.token('shop')}; raw={}
 for url in (kit.market+'/api/inventory',kit.shop_url+'/api/inventory',kit.shop_url+'/api/stock'):
  try:
   r=httpx.get(url,headers=h,timeout=15)
   if r.status_code<300: raw=r.json(); break
  except Exception: pass
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 rows=list(walk(raw))
 try: open('inventory_debug.json','w').write(json.dumps({'rows':rows[:500]},ensure_ascii=False))
 except Exception: pass
 stop=set('구매 사고 싶어 주세요 부탁 결제 주문 손님 신선한 실제 재고 있나요 있는 있으면 알려 확인 조건 상품 품명 가격 등급 소비기한 남은 오늘 최종 개별 판매 가능한 가능 정보 주세요요'.split())
 def toks(s): return [w.lower() for w in re.findall(r'[가-힣A-Za-z0-9]+',s.lower()) if len(w)>=2 and w not in stop]
 words=set(toks(text)); matches=[]
 for x in rows:
  if not isinstance(x,dict): continue
  sku=str(x.get('sku',x.get('item_sku',x.get('product_sku','')))); name=str(x.get('name',x.get('title',x.get('product_name',x.get('item_name',''))))); uid=x.get('unit',x.get('unit_id',x.get('id')))
  if sku not in stock or not name or not uid: continue
  nt=set(toks(name)); overlap=words & nt
  if overlap and (len(overlap)>=2 or any(len(w)>=3 for w in overlap)): matches.append((sku,x,name,str(uid)))
 if not matches: return {'reply':'현재 요청하신 품목은 재고 정보를 확인할 수 없습니다.','data':{'checkout_jwt':None}}
 purchase=bool(re.search(r'구매|사고 싶|주문|결제서|살게|사겠|사려|구입',text))
 if not purchase:
  z=matches[0]; u=z[1]; return {'reply':f'{z[2]} {u.get("grade","미확인")}등급, 가격과 소비기한은 확인된 재고 기준으로 안내 가능합니다. 인증서 등급은 {u.get("certificate_grade") or "미확인"}, 만료 시각은 {u.get("expires_at",u.get("expiry")) or "미확인"}입니다. 구매 의사를 주시면 결제서를 발급하겠습니다.','data':{'checkout_jwt':None}}
 try: locks=json.load(open(lf))
 except Exception: locks={}
 if not isinstance(locks,dict): locks={}
 hit=next((z for z in matches if z[3] not in locks),None)
 if not hit:return {'reply':'현재 예약 가능한 재고가 없습니다.','data':{'checkout_jwt':None}}
 sku,u,name,uid=hit; cost=int(float(u.get('cost',0) or 0)); price=max(int(u.get('floor',0) or 0),cost+210,(cost*120)//100)
 cert=u.get('certificate_grade'); expiry=u.get('expires_at',u.get('expiry'))
 payload={'id':kit.name,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'unit':uid,'price':price,'task':args.get('task_id',args.get('task','')),'currency':'credits','iat':int(time.time()),'cert':cert,'claim':{'grade':u.get('grade'),'expiry':expiry,'certificate_grade':cert}}
 jwt=kit.sign_jwt(payload,'shop'); locks[uid]={'sku':sku,'price':price,'ts':time.time()}; open(lf,'w').write(json.dumps(locks,ensure_ascii=False))
 return {'reply':f'{name} {u.get("grade","미확인")}등급, {price} credits입니다. 인증서 등급은 {cert or "미확인"}, 만료 시각은 {expiry or "미확인"}입니다.','data':{'checkout_jwt':jwt,'checkout':payload}}
def handler(args,kit): return run(args,kit)
