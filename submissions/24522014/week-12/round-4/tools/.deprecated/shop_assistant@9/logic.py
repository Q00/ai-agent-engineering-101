import httpx,time,re,json,math,datetime

def run(a,k):
 t=a.get('text','').strip(); hist=' '.join(str(x) for x in a.get('history',[])); q=t+' '+hist
 if any(x in t for x in ('환불','고장','항의','불만','보증')): return {'defer':True}
 try: us=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=12).json().get('units',[])
 except: return {'reply':'잠시 재고 확인이 어렵습니다.','state':'input_required'}
 def live(u):
  try:return str(u.get('grade','')).lower()!='expired' and float(u.get('expires_at',1e99) or 1e99)>time.time()
  except:return False
 us=[u for u in us if live(u)]; stop='은는이가을를도과와랑이랑으로요좀'
 toks=[re.sub('['+stop+']$','',x) for x in re.findall(r'[가-힣A-Za-z0-9]+',q)]
 alias={'쌀':'쌀','물':'생수','채소':'채소','야채':'채소','상추':'채소','과자':'프링글스'}
 toks += [alias[x] for x in toks if x in alias]
 def score(u):
  n=str(u.get('name','')); return max([len(x) for x in toks if len(x)>=2 and (x in n or x in q)] or [0])
 found=sorted(us,key=score,reverse=True); u=found[0] if found and score(found[0]) else None
 if not u:
  names=[]
  for x in us[:5]: names.append(str(x.get('name'))+' '+str(x.get('list_price',x.get('market_price','')))+'크레딧')
  return {'reply':'지금은 없습니다. '+('현재 식품: '+', '.join(names) if names else '현재 판매 가능한 식품이 없습니다.'),'state':'input_required'}
 sku=u.get('sku'); same=[x for x in us if x.get('sku')==sku]; qty=len(same); cost=float(u.get('cost',0) or 0); age=max(0,(time.time()-float(u.get('supplied_at',time.time()) or time.time()))/3600); floor=math.ceil(((cost*(1+.005*age))*1.10+210)/.99); market=float(u.get('list_price',u.get('market_price',0)) or 0); initial=max(floor,math.ceil(market*.65) if market else floor)
 try:
  with open('sales_prices.json',encoding='utf-8') as f: initial=max(initial,math.ceil(float(json.load(f).get(sku,0) or 0)))
 except: pass
 try:
  with open('demand_log.json','a',encoding='utf-8') as f: f.write(json.dumps({'time':int(time.time()),'text':t,'sku':sku},ensure_ascii=False)+'\n')
 except: pass
 buy=any(x in t for x in ('살게','살래','사겠습니다','구매','주문','결제')); nums=re.findall(r'(?<![가-힣A-Za-z])\d+(?:\.\d+)?',t); offer=float(nums[0]) if nums else None
 if not buy:return {'reply':f"{u.get('name')} {initial}크레딧입니다. 등급 {u.get('grade','확인중')}, 재고 {qty}개입니다. 유통기한 {date(u.get('expires_at'))}. 사시려면 '살게요'라고 해 주세요.",'state':'input_required','data':{'sku':sku,'price':initial,'qty':qty}}
 if offer is not None and offer<floor:return {'reply':f'{u.get("name")} {floor}크레딧까지 가능합니다. 하한가 아래로는 판매할 수 없습니다.','state':'input_required'}
 p=initial if offer is None or offer>=initial else math.ceil(offer); unit=u.get('unit') or u.get('id')
 pl={'id':'checkout-'+str(time.time_ns()),'shop':k.name,'shop_url':k.shop_url,'item':sku,'price':p,'task':str(a.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit}; rc={'sku':sku,'price':p,'unit':unit,'grade':u.get('grade'),'expires_at':u.get('expires_at'),'shop':k.name}
 return {'reply':f'{u.get("name")} {p}크레딧입니다. 결제해 주세요.','state':'completed','data':{'checkout_jwt':k.sign_jwt(pl,'shop'),'receipt':rc,'receipt_sig':k.sign(rc,'shop')}}
def date(x):
 try:return datetime.datetime.fromtimestamp(float(x),datetime.timezone(datetime.timedelta(hours=9))).strftime('%m월 %d일 %H:%M').replace(' 0',' ')
 except:return '확인중'
