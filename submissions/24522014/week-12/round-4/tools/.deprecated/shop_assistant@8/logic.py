import httpx,time,re,json,math

def expired(u):
 if str(u.get('grade','')).lower()=='expired': return True
 try:return u.get('expires_at') is not None and float(u['expires_at'])<=time.time()
 except:return False

def number(t):
 s=t.replace(',',''); m=re.search(r'(?<![A-Za-z가-힣])(\d+(?:\.\d+)?)\s*만\s*(?:원|크레딧)?',s)
 if m:return float(m.group(1))*10000
 for m in re.finditer(r'(?<![A-Za-z가-힣])(\d+(?:\.\d+)?)',s):
  if not any(x in s[m.end():m.end()+3] for x in ('kg','개','g','리터','L')): return float(m.group(1))
 return None

def run(args,kit):
 t=args.get('text','').strip()
 if not t or any(x in t for x in ('환불','고장','항의','불만')): return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); allu=r.json().get('units',[])
 except:return {'reply':'잠시 재고 확인이 어렵습니다.','state':'input_required'}
 words=[x for x in re.split(r'\s+',t) if len(x)>1]; valid=[u for u in allu if not expired(u)]
 found=[u for u in valid if str(u.get('sku','')).lower() in t.lower() or str(u.get('name','')) in t or any(w in str(u.get('name','')) for w in words)]
 if not found:return {'defer':True}
 sku=found[0].get('sku'); same=[u for u in valid if u.get('sku')==sku]; same.sort(key=lambda u:float(u.get('expires_at',1e30) or 1e30)); u=same[0]; qty=len(same)
 cost=float(u.get('cost',0) or 0); age=max(0,(time.time()-float(u.get('supplied_at',time.time()) or time.time()))/3600); floor=math.ceil(((cost+cost*.005*age)*1.10+210)/.99)
 market=float(u.get('list_price',u.get('market_price',u.get('retail_price',0))) or 0); recent=0
 try:
  with open('sales_prices.json',encoding='utf-8') as f: recent=float(json.load(f).get(sku,0) or 0)
 except: pass
 initial=math.ceil(max(floor,recent if recent else market*.65 if market else floor))
 buying=any(x in t for x in ('살래','살게','사겠습니다','할게','구매','주문','결제')); offer=number(t)
 if not buying:return {'reply':f"{u.get('name')} {initial}크레딧입니다. 등급 {u.get('grade','확인중')}, 재고 {qty}개입니다.",'state':'input_required','data':{'sku':sku,'price':initial,'qty':qty}}
 if offer is None:p=initial
 elif offer>=initial:p=initial
 else:p=math.ceil(offer)
 if p<floor:
  retry=max(floor,math.ceil(initial*.97))
  return {'reply':f"{u.get('name')} {retry}크레딧까지 가능합니다. 하한가 아래로는 판매할 수 없습니다.",'state':'input_required','data':{'sku':sku,'price':retry,'qty':qty}}
 if p<floor:return {'reply':'하한가 아래로는 판매할 수 없습니다.','state':'input_required'}
 unit=u.get('unit') or u.get('id')
 if not unit:return {'defer':True}
 pl={'id':'checkout-'+str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit}; rc={'sku':sku,'price':p,'unit':unit,'grade':u.get('grade'),'expires_at':u.get('expires_at'),'shop':kit.name}
 return {'reply':f"{u.get('name')} {p}크레딧입니다. 등급 {u.get('grade','확인중')}, 유통기한 {u.get('expires_at','확인중')}입니다. 주문을 열어 결제해 주세요.",'state':'completed','data':{'checkout_jwt':kit.sign_jwt(pl,'shop'),'receipt':rc,'receipt_sig':kit.sign(rc,'shop')}}
