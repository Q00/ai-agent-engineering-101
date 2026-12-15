import httpx,time,re,json,math

def run(a,k):
 t=a.get('text','').strip();q=t+' '+' '.join(map(str,a.get('history',[])))
 if any(x in t for x in ('환불','고장','항의','불만','보증')):return {'defer':True}
 try:us=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=12).json().get('units',[])
 except:return {'reply':'잠시 재고 확인이 어렵습니다.','state':'input_required'}
 def live(u):
  try:
   if str(u.get('grade','')).lower()=='expired':return False
   e=u.get('expires_at')
   return e is None or float(e)>time.time()
  except:return False
 us=[u for u in us if live(u)]
 stop='은는이가을를도과와랑으로요좀'
 toks=[re.sub('['+stop+']+$','',x) for x in re.findall(r'[가-힣A-Za-z0-9]+',q)]
 toks=[x for x in toks if x]
 alias={'쌀':'쌀','물':'생수','야채':'채소','상추':'채소','채소':'채소','과자':'프링글스','계란':'계란','달걀':'계란','우유':'우유'}
 toks+= [alias[x] for x in toks if x in alias]
 def score(u):
  n=str(u.get('name',''));return max([len(x) for x in toks if x and x in n] or [0])
 fs=sorted(us,key=lambda u:(score(u)==0,-score(u),0 if u.get('expires_at') is not None else 1,float(u.get('expires_at') or 1e99)),reverse=False)
 u=fs[0] if fs and score(fs[0]) else None
 if not u:
  foods=[x for x in us if x.get('expires_at') is not None][:6]
  if not foods:return {'reply':'찾으시는 물건은 지금 없습니다.','state':'input_required'}
  lst=', '.join(f"{x.get('name')} {max(1,math.ceil(float(x.get('list_price',x.get('market_price',0)) or 0)*.65))}크레딧" for x in foods)
  if any(x in t for x in ('안녕','뭐 있','뭐 파','목록')) or t in('안녕하세요',):return {'reply':f'지금 있는 식품: {lst}','state':'input_required'}
  return {'reply':f'찾으시는 물건은 지금 없습니다. 있는 식품: {lst}','state':'input_required'}
 sku=u.get('sku');qty=sum(x.get('sku')==sku for x in us);cost=float(u.get('cost',0) or 0);age=max(0,(time.time()-float(u.get('supplied_at',time.time()) or time.time()))/3600);floor=math.ceil(((cost*(1+.005*age))*1.10+210)/.99);market=float(u.get('list_price',u.get('market_price',0)) or 0);initial=max(floor,math.ceil(market*.65) if market else floor)
 goods=u.get('kind')=='goods' or (u.get('kind') is None and u.get('expires_at') is None)
 if goods and market>0:
  lp=int(market)
  if lp>=1000000:floor=-(-lp*50//100);initial=-(-lp*60//100)
  else:floor=-(-lp*55//100);initial=-(-lp*62//100)
 elif not goods:
  try:
   with open('sales_prices.json',encoding='utf-8') as f:initial=max(initial,math.ceil(float(json.load(f).get(sku,0) or 0)))
  except:pass
 try:
  with open('demand_log.json','a',encoding='utf-8') as f:f.write(json.dumps({'time':int(time.time()),'text':t,'sku':sku},ensure_ascii=False)+'\n')
 except:pass
 buy=any(x in t for x in ('살게','살래','사겠습니다','구매','주문','결제')) and not any(x in t for x in ('가능','가능하면','구매 가능','있나요','있어요'))
 raw=re.findall(r'(?<![가-힣A-Za-z])\d+(?:\.\d+)?',t);nums=[]
 for x in raw:
  if not re.search(r'\d+(?:\.\d+)?\s*(?:kg|g|L|l|개|병|팩|봉)',t[max(0,t.find(x)):t.find(x)+len(x)+4]):nums.append(x)
 offer=float(nums[0]) if nums else None
 if not buy:return {'reply':f'{u.get("name")} {initial}크레딧입니다. 등급 {u.get("grade","확인중")}, 재고 {qty}개입니다.','state':'input_required'}
 if offer is not None and offer<floor:return {'reply':f'{u.get("name")} {max(floor,math.ceil(initial*0.97))}크레딧까지 가능합니다.','state':'input_required'}
 p=initial if offer is None or offer>=initial else math.ceil(offer);unit=u.get('unit') or u.get('id');pl={'id':'checkout-'+str(time.time_ns()),'shop':k.name,'shop_url':k.shop_url,'item':sku,'price':p,'task':str(a.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit,'claim':u.get('grade')};rc={'sku':sku,'price':p,'unit':unit,'grade':u.get('grade'),'expires_at':u.get('expires_at'),'shop':k.name};return {'reply':f'{u.get("name")} {p}크레딧입니다. 결제해 주세요.','state':'completed','data':{'checkout_jwt':k.sign_jwt(pl,'shop'),'receipt':rc,'receipt_sig':k.sign(rc,'shop')}}
