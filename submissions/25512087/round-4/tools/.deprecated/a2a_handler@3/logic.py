import httpx,time,math,uuid

def run(args,kit):
 text=(args.get('text') or '').strip(); data=args.get('data') or {}
 if not isinstance(data,dict): data={}
 order=data.get('order') if isinstance(data.get('order'),dict) else data
 sku=order.get('sku') or order.get('item') or ''
 acceptable=order.get('acceptable') or []
 if not isinstance(acceptable,list): acceptable=[]
 try:
  r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); units=r.json().get('units',[])
 except Exception:
  return {'reply':'재고 확인이 잠시 지연됩니다. 상품 SKU를 보내 주세요.','state':'input_required'}
 matches=[u for u in units if u.get('sku') in acceptable or (sku and u.get('sku')==sku) or (u.get('sku','').lower() in text.lower()) or (u.get('name') and u['name'] in text)]
 if not matches:
  offers=[]
  for u in units:
   if u.get('sku') not in [x['sku'] for x in offers]: offers.append({'sku':u.get('sku'),'name':u.get('name')})
  return {'reply':'재고 상품의 SKU를 보내 주시면 인증서와 최종가, 결제용 서명을 바로 드립니다.','data':{'상품':offers[:30]},'state':'input_required'}
 now=time.time()
 try: minimum=max(0,float(order.get('use_within_hours') or 0))*3600
 except (ValueError,TypeError): minimum=0
 matches=[u for u in matches if not u.get('expires_at') or u['expires_at']>now+minimum]
 if not matches: return {'reply':'해당 조건에 맞는 유효 재고가 없습니다.','state':'completed'}
 def price(u):
  p=math.ceil((int(u['cost'])*1.15+210)/0.99)
  while p-p//100-210<int(u['cost']): p+=1
  return p
 budget=order.get('budget')
 if isinstance(budget,(int,float)): matches=[u for u in matches if price(u)<=budget]
 if not matches: return {'reply':'예산 안에서 원가와 수수료를 충족하는 재고가 없습니다.','state':'completed'}
 u=min(matches,key=lambda x:(price(x),x.get('expires_at') or float('inf')))
 p=price(u)
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':args.get('task_id') or str(uuid.uuid4()),'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'claim':u['grade']}
 jwt=kit.sign_jwt(payload,'shop'); lp=u.get('list_price') or 0
 discount=round((1-p/lp)*100,1) if lp else None
 exp=u.get('expires_at'); life='기한 없음' if not exp else '남은 기한 약 %.1f시간'%((exp-now)/3600)
 comparison=('정가 대비 %s%% 할인'%discount if discount is not None and discount>=0 else '정가 대비 %s%% 높은 가격'%abs(discount) if discount is not None else '정가 정보 없음')
 return {'reply':f"{u['name']} {p:,}크레딧 ({comparison}). 현재 {u['grade']}등급, {life}. 인증서와 서명 체크아웃을 함께 드립니다. 1개 기준입니다.",'data':{'checkout_jwt':jwt,'certificate':u['cert'],'grade':u['grade'],'expires_at':exp,'price':p,'sku':u['sku']},'state':'completed'}