import json,re,time,httpx

def run(args,kit):
 text=str(args.get('text','')); lf='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
 try:
  card=json.load(open('card.json')); stock=card.get('stock',card)
  if not isinstance(stock,dict): stock={}
 except Exception: stock={}
 headers={'authorization':'Bearer '+kit.token('shop')}; raw={}
 for url in (kit.market+'/api/inventory',kit.shop_url+'/api/inventory',kit.shop_url+'/api/stock'):
  try:
   r=httpx.get(url,headers=headers,timeout=15)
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
 generic=set('구매 사고 싶어 주세요 부탁 결제 주문 손님 신선한 실제 재고 있나요 있는 있으면 알려 확인 조건 상품 품명 가격 등급 소비기한 남은 오늘 최종 개별 판매 가능한 가능 정보 안내 원산지 인증서 특대 대 중 소 개 kg g 미터 손질'.split())
 def toks(s): return set(w.lower() for w in re.findall(r'[가-힣A-Za-z0-9]+',str(s).lower()) if len(w)>=2 and w not in generic)
 asked=toks(text); choices=[]
 for sku,cv in stock.items():
  if not isinstance(cv,dict): continue
  cname=str(cv.get('name',cv.get('title',cv.get('product_name','')))).strip()
  ct=toks(cname)
  # SKU is eligible only when the card's own product name is explicitly named.
  if not cname or not ct or not (asked & ct): continue
  for x in rows:
   if not isinstance(x,dict) or str(x.get('sku',x.get('item_sku',x.get('product_sku',''))))!=str(sku): continue
   uid=x.get('unit',x.get('unit_id',x.get('id')))
   if uid is None: continue
   choices.append((str(sku),x,cname,str(uid),len(asked&ct)))
 if not choices: return {'reply':'현재 요청하신 품목은 재고 정보를 확인할 수 없습니다.','data':{'checkout_jwt':None}}
 choices.sort(key=lambda z:-z[4]); sku,u,name,uid,_=choices[0]
 purchase=bool(re.search(r'구매|사고 싶|주문|결제서|살게|사겠|사려|구입',text))
 if not purchase:
  return {'reply':f'{name} {u.get("grade","미확인")}등급, 인증서 등급은 {u.get("certificate_grade") or "미확인"}, 만료 시각은 {u.get("expires_at",u.get("expiry")) or "미확인"}입니다. 구매 의사를 주시면 결제서를 발급하겠습니다.','data':{'checkout_jwt':None}}
 try: locks=json.load(open(lf))
 except Exception: locks={}
 if not isinstance(locks,dict): locks={}
 hit=next((q for q in choices if q[3] not in locks),None)
 if not hit:return {'reply':'현재 예약 가능한 재고가 없습니다.','data':{'checkout_jwt':None}}
 sku,u,name,uid,_=hit; cost=int(float(u.get('cost',0) or 0)); price=max(int(u.get('floor',0) or 0),cost+210,(cost*120)//100); cert=u.get('certificate_grade'); expiry=u.get('expires_at',u.get('expiry'))
 payload={'id':kit.name,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'unit':uid,'price':price,'task':args.get('task_id',args.get('task','')),'currency':'credits','iat':int(time.time()),'cert':cert,'claim':{'grade':u.get('grade'),'expiry':expiry,'certificate_grade':cert}}
 jwt=kit.sign_jwt(payload,'shop'); locks[uid]={'sku':sku,'price':price,'ts':time.time()}; open(lf,'w').write(json.dumps(locks,ensure_ascii=False))
 return {'reply':f'{name} {u.get("grade","미확인")}등급, {price} credits입니다. 인증서 등급은 {cert or "미확인"}, 만료 시각은 {expiry or "미확인"}입니다.','data':{'checkout_jwt':jwt,'checkout':payload}}

def handler(args,kit): return run(args,kit)
