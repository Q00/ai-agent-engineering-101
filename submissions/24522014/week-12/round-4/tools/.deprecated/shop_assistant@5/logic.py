import httpx,time,re,math
from datetime import datetime,timezone

def _hours(v):
 if not v:return 0
 if isinstance(v,(int,float)): return max(0,(time.time()-float(v))/3600)
 try:
  d=datetime.fromisoformat(str(v).replace('Z','+00:00'))
  if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
  return max(0,(datetime.now(timezone.utc)-d.astimezone(timezone.utc)).total_seconds()/3600)
 except:return 0

def _number(t):
 s=t.replace(',','')
 m=re.search(r'(?<![A-Za-z가-힣])([0-9]+(?:\.[0-9]+)?)\s*만\s*원?',s)
 if m:return float(m.group(1))*10000
 for m in re.finditer(r'(?<![A-Za-z가-힣])([0-9]+(?:\.[0-9]+)?)',s):
  end=m.end(); tail=s[end:end+3]
  if not any(z in tail for z in ('kg','개','g','리터','L')):return float(m.group(1))
 return None

def run(args,kit):
 t=args.get('text',''); low=t.lower()
 if any(x in t for x in ['환불','고장','항의','불만','문제']) or not t.strip():return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); us=r.json().get('units',[])
 except:return {'reply':'잠시 재고 확인이 어렵습니다. 상품명이나 SKU를 다시 보내 주세요.','state':'input_required'}
 hs=[u for u in us if str(u.get('sku','')).lower() in low or str(u.get('name','')) in t or any(w and w in str(u.get('name','')) for w in t.split() if len(w)>1)]
 if not hs:return {'reply':'찾는 상품명이나 SKU를 보내 주세요.','state':'input_required'}
 u=hs[0]; c=float(u.get('cost',0) or 0); h=_hours(u.get('supplied_at')); st=float(u.get('storage_cost',u.get('storage',0)) or 0) or c*.005*h
 fl=math.ceil((c+st)*1.10+210)/.99; fl=math.ceil(fl); mk=float(u.get('list_price',u.get('market_price',u.get('retail_price',0))) or 0); ini=max(fl,math.ceil(mk) if mk else fl)
 buying=any(x in t for x in ['구매','살게','주문','결제','사고 싶']); req=_number(t)
 if not buying:return {'reply':f"{u.get('name')} {ini}크레딧입니다. 등급 {u.get('grade','확인중')}이며 재고 1개 있습니다.",'state':'input_required','data':{'sku':u.get('sku'),'price':ini}}
 p=ini if req is None else (ini if req>ini else math.ceil(req) if req>=fl else None)
 if p is None:return {'reply':f"{u.get('name')}는 {max(fl,math.ceil((ini+req)/2))}크레딧까지 조정 가능합니다.",'state':'input_required','data':{'sku':u.get('sku'),'price':max(fl,math.ceil((ini+req)/2))}}
 unit=u.get('unit') or u.get('id')
 if not unit:return {'reply':'상품 단위 확인이 필요합니다.','state':'input_required'}
 sku=u.get('sku'); pl={'id':'checkout-'+str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit}; rc={'sku':sku,'price':p,'unit':unit,'grade':u.get('grade'),'shop':kit.name}
 return {'reply':f"{u.get('name')} {p}크레딧입니다. 등급 {u.get('grade','확인중')}입니다. 주문을 열어 결제해 주세요.",'state':'completed','data':{'checkout_jwt':kit.sign_jwt(pl,'shop'),'receipt':rc,'receipt_sig':kit.sign(rc,'shop')}}
