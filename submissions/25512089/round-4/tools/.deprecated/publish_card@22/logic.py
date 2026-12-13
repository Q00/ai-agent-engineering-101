import json,time,math,httpx
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 try:
  if kit.testing: units=[{'sku':'G00b8acf0','name':'생수','grade':'B','cost':2500,'kind':'food','supplied_at':time.time(),'expires_at':time.time()+100000,'expenses':0},{'sku':'G00b8acf0','name':'생수','grade':'B','cost':2600,'kind':'food','supplied_at':time.time(),'expires_at':time.time()+100000,'expenses':0}]; rate=.01; fixed=420
  else:
   c=httpx.get(kit.market+'/api/chain',timeout=15).json(); rate=float(c['market_fee_bps'])/10000; fixed=float(c['network_fee_credits']); units=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15).json().get('units',[])
  if not 0<=rate<1 or fixed<0:return {'ok':False,'error':'판매 수수료를 검증할 수 없습니다.'}
 except Exception:return {'ok':False,'error':'재고 또는 수수료를 확인할 수 없습니다.'}
 now=time.time(); groups={}
 for u in units:
  try:
   cost=float(u['cost']); supplied=float(u['supplied_at']); exp=float(u['expires_at'])
   if cost<0 or supplied>now+60 or exp<=now:continue
   sku=str(u['sku']).strip(); name=str(u['name']).strip(); grade=str(u['grade']).upper(); kind=str(u.get('kind','')).lower(); expense=float(u.get('expenses',0) if kind in ('food','식품','perishable') else u.get('storage_cost',u.get('storage_fee',0)))
   age=now-supplied; margin=.10 if age<21600 else (.05 if age<43200 else (.01 if age<86400 else 0)); margin=0 if exp-now<=43200 else margin
   price=math.ceil((cost+expense+cost*margin+fixed)/(1-rate)); net=price-math.floor(price*rate)-fixed-cost-expense
   if sku and name and grade and expense>=0 and net>=0: groups.setdefault((sku,name,grade),[]).append(price)
  except:pass
 lines=[]; skills=[]; seen=set()
 for (sku,name,grade),prices in groups.items():
  prices.sort(); lines.append(f'{name} ({sku}) {grade}등급 {len(prices)}개, 가격 {", ".join(map(str,prices))}크레딧'); sid=f'checkout-{sku}-{grade}'.lower()
  if sid not in seen: seen.add(sid); skills.append({'id':sid,'name':f'{name} 주문','description':f'{sku} {grade}등급 주문','tags':['주문','checkout'],'examples':[f'{sku} {grade}등급 구매']})
 card={'name':kit.name,'description':'현재 판매 재고: '+('; '.join(lines) if lines else '없음')+'. 주문 시 재고·가격·소비기한을 재확인합니다. 한국어로 문의해 주세요.','version':'4.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':skills or [{'id':'inventory-checkout','name':'재고 확인 및 주문','description':'현재 재고를 확인합니다.','tags':['checkout'],'examples':['상품 구매']}],'roles':['shop']}
 with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
 return {'ok':True,'card':card}