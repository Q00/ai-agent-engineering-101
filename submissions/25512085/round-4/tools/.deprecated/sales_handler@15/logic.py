import os,json,time,re,math,threading,httpx
R={'A':3,'B':2,'C':1}; _mem_lock=threading.Lock()
def norm(x): return re.sub(r'[^0-9a-z가-힣]','',str(x).lower())
def _load():
 try:
  with open('reserved_units.json',encoding='utf-8') as f:return json.load(f)
 except Exception:return {}
def _save(x):
 with open('reserved_units.json.tmp','w',encoding='utf-8') as f:
  json.dump(x,f,ensure_ascii=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace('reserved_units.json.tmp','reserved_units.json')
def run(args,kit):
 text=args.get('text','') or ''; data=args.get('data') or {}; task=str(args.get('task_id',''))
 if any(w in text for w in ('추천','비교','환불','불량','파손','흥정')): return {'defer':True}
 sku=str(data.get('sku') or (re.search(r'\bG[0-9A-Za-z]+\b',text) or [None])[0] or '')
 unit=str(data.get('unit') or (re.search(r'\bu-[0-9A-Za-z]+\b',text) or [None])[0] or '')
 try: qty=int(data.get('qty',1))
 except Exception:return {'reply':'주문 수량을 숫자로 알려 주세요.','state':'input_required'}
 if qty!=1:return {'reply':'결제서는 실물 1개씩 발행합니다. 원하시는 상품을 한 단위씩 말씀해 주세요.','state':'input_required'}
 if not sku and not unit:return {'defer':True}
 try:
  with open('policy.json',encoding='utf-8') as f: policy=json.load(f)
  res=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);res.raise_for_status(); raw=res.json()
 except Exception:return {'reply':'공식 재고 확인 중입니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
 units=raw.get('units',raw if isinstance(raw,list) else []); now=time.time()
 with _mem_lock:
  book=_load(); active={k:v for k,v in book.items() if isinstance(v,dict) and float(v.get('until',0))>now}
  mine=[v for v in active.values() if v.get('task_id')==task and task]
  if mine:
   u=next((x for x in units if str(x.get('unit',x.get('id')))==str(mine[0].get('unit'))),None)
   if u:
    p=mine[0]['price']; payload=mine[0]['payload'];return {'reply':str(u.get('name'))+' 결제 견적을 다시 안내드립니다. 총액 '+str(p)+'크레딧입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'unit':payload['unit'],'sku':payload['item'],'price':p,'total_price':p},'state':'completed'}
  candidates=[u for u in units if not u.get('expired') and not u.get('is_expired') and str(u.get('unit',u.get('id'))) not in active and (str(u.get('unit',u.get('id')))==unit if unit else str(u.get('sku'))==sku)]
  if len(candidates)!=1:
   if not candidates:return {'reply':'요청하신 실물은 현재 판매 가능 재고가 없습니다.','state':'completed'}
   return {'reply':'같은 SKU에 실물이 여러 개입니다. 실물 ID 또는 원하는 등급을 알려 주세요.','state':'input_required'}
  u=candidates[0]; grade=str(u.get('grade',''))
  if grade not in R:return {'reply':'인증 등급을 확인할 수 없어 판매를 보류합니다.','state':'input_required'}
  cost=float(u.get('cost',0)); margin=float(policy.get('target_margin_pct',18)); price=math.ceil((cost*(1+margin/100)+210)/.99)
  ident=str(u.get('unit',u.get('id'))); payload={'id':'checkout-'+ident,'shop':kit.name,'shop_url':kit.shop_url,'item':u.get('sku'),'price':price,'task':task or 'a2a-'+ident,'currency':'credits','iat':int(now),'unit':ident,'cert':u.get('cert'),'claim':grade,'warranty_hours':0}
  active[ident]={'unit':ident,'until':now+120,'task_id':task,'price':price,'payload':payload};_save(active)
 exp=u.get('expires_at','미확인')
 return {'reply':str(u.get('name'))+' 1개를 120초 예약했습니다. '+grade+'등급, 소비기한 '+str(exp)+', 총액 '+str(price)+'크레딧입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'unit':ident,'sku':u.get('sku'),'price':price,'total_price':price,'grade':grade,'expires_at':exp,'cert':u.get('cert')},'state':'completed'}
