import json,os,re,time,math,httpx

def run(a,kit):
 t=a.get('text',''); d=a.get('data') or {}; p='sales_ledger.json'
 def log(x):
  try: z=json.load(open(p))
  except: z=[]
  z.append(x); json.dump(z,open(p,'w'),ensure_ascii=False)
 if int(d.get('qty',1) or 1)>3 or re.search(r'\b(대량|bulk|도매)\b',t,re.I): return {'defer':True}
 h={'authorization':'Bearer '+kit.token('shop')}
 try: inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=10).json()
 except Exception: return {'defer':True}
 us=inv.get('units',[]); sku=d.get('sku'); cat=d.get('category')
 if not sku:
  m=re.search(r'(?:sku|상품)\s*[:#]?\s*([\w-]+)',t,re.I); sku=m.group(1) if m else None
 if not sku and not cat: return {'defer':True}
 avail=[u for u in us if (not sku or u.get('sku')==sku) and (not cat or u.get('category')==cat)]
 if not avail and cat:
  same=[u for u in us if u.get('category')==cat]
  if same:
   budget=int(d.get('budget',0) or 0); avail=[min(same,key=lambda u:abs(int(u.get('cost',0))-budget))]
 if not avail:
  log({'time':time.time(),'who':a.get('claimed_from'),'text':t,'sku':sku,'sold':False,'reason':'no_stock'})
  return {'reply':'현재 해당 카테고리 재고가 없습니다. 입고 예정이나 예산을 알려주시면 안내드리겠습니다.','state':'input_required'}
 u=avail[0]; cost=int(u.get('cost',0)); floor=math.ceil((cost*1.1+210)/.99); listed=int(u.get('list_price',u.get('price',floor)) or floor); listed=max(floor,listed)
 offer=d.get('offer'); accept=bool(d.get('accept') is True or re.search(r'(?:네|동의|진행|결제할게요|구매 확정)',t))
 if offer is not None: price=max(floor,min(listed,int(offer)))
 elif re.search(r'90\s*%',t): price=max(floor,math.floor(listed*.9))
 elif re.search(r'80\s*%',t): price=max(floor,math.floor(listed*.8))
 else: price=listed
 unit=u.get('unit'); now=time.time()
 try: old=json.load(open(p))
 except: old=[]
 reserved={x.get('unit') for x in old if x.get('reserved_until',0)>now and not x.get('settled') and not x.get('cancelled')}
 if unit in reserved: return {'reply':'죄송하지만 방금 다른 손님이 해당 상품을 예약했습니다. 다른 상품을 안내드리겠습니다.','state':'input_required'}
 base={'time':now,'who':a.get('claimed_from'),'text':t,'sku':u.get('sku'),'asked_price':offer if offer is not None else listed,'final_price':price,'sold':False}
 if not accept:
  log(base); return {'reply':f"{u.get('name',u.get('sku'))} 현재 등급 {u.get('grade')}입니다. 정가 {listed}크레딧, 제안가는 {price}크레딧(최저 {floor})입니다. 이 가격으로 결제 진행할까요?",'state':'input_required'}
 qty=int(d.get('qty',1) or 1); base.update({'reserved_until':now+600,'unit':unit,'qty':qty}); log(base)
 payload={'sku':u.get('sku'),'unit':unit,'qty':qty,'price':price,'buyer':d.get('buyer',a.get('claimed_from')),'task_id':a.get('task_id')}
 return {'reply':f"{u.get('name',u.get('sku'))} {qty}개, 개당 {price}크레딧입니다. 현재 등급은 {u.get('grade')}입니다. 예약 후 결제 정보를 보냅니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':u.get('sku'),'unit':unit,'price':price},'state':'completed'}
