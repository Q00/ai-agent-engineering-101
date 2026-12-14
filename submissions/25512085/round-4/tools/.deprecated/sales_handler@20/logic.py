import os,json,time,re,math,threading,httpx
R={'A':3,'B':2,'C':1};BOOK='reserved_units.json';MEM=threading.Lock()
def _id(u):return str(u.get('unit',u.get('id','')))
def _load():
 try:
  with open(BOOK,encoding='utf-8') as f:
   x=json.load(f);return x if isinstance(x,dict) else {}
 except FileNotFoundError:return {}
def _save(x):
 with open(BOOK+'.tmp','w',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace(BOOK+'.tmp',BOOK)
def _cleanup(book,now):
 changed=False
 for k,v in list(book.items()):
  if not isinstance(v,dict):continue
  if v.get('status') in ('payment_reported','settlement_pending','settled','refund_pending'):continue
  if v.get('status','pending')=='pending' and float(v.get('until',0) or 0)<=now:del book[k];changed=True
 return changed
def run(args,kit):
 text=str(args.get('text','') or '');data=args.get('data') if isinstance(args.get('data'),dict) else {};task=str(args.get('task_id','') or '')
 if any(x in text for x in ('추천','비교','환불','불량','파손','흥정')):return {'defer':True}
 sku=str(data.get('sku') or (re.search(r'\bG[0-9A-Za-z]+\b',text) or [None])[0] or '');uid=str(data.get('unit') or (re.search(r'\bu-[0-9A-Za-z]+\b',text) or [None])[0] or '')
 try:qty=int(data.get('qty',1))
 except Exception:return {'reply':'주문 수량을 숫자로 알려 주세요.','state':'input_required'}
 if qty!=1:return {'reply':'결제서는 인증 실물 1개씩 발행합니다. 상품을 한 단위씩 말씀해 주세요.','state':'input_required'}
 if not sku and not uid:return {'defer':True}
 try:
  r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=12);r.raise_for_status();raw=r.json();units=raw.get('units',raw if isinstance(raw,list) else [])
  try:
   with open('policy.json',encoding='utf-8') as f:policy=json.load(f)
  except Exception:policy={'target_margin_pct':18}
 except Exception:return {'reply':'공식 재고를 확인 중입니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
 now=time.time()
 with MEM:
  book=_load();changed=_cleanup(book,now);old=next((v for v in book.values() if isinstance(v,dict) and task and v.get('task_id')==task),None)
  if old:
   if old.get('status') in ('payment_reported','settlement_pending','settled','refund_pending'):
    if changed:_save(book)
    return {'reply':'기존 결제·정산 상태를 공식 원장에서 확인 중입니다.','state':'input_required'}
   u=next((q for q in units if _id(q)==str(old.get('unit'))),None)
   if not u:
    if changed:_save(book)
    return {'reply':'기존 결제 견적의 공식 상태를 확인 중입니다.','state':'input_required'}
   p=old.get('payload',{});price=int(old.get('price',p.get('price',0)));jwt=old.get('checkout_jwt') or kit.sign_jwt(p,'shop')
   if changed:_save(book)
   return {'reply':str(u.get('name','상품'))+' 기존 결제 견적입니다. 총액 '+str(price)+'크레딧입니다.','data':{'checkout_jwt':jwt,'unit':p.get('unit'),'sku':p.get('item'),'price':price,'total_price':price,'grade':p.get('claim'),'expires_at':u.get('expires_at')},'state':'completed'}
  held={str(v.get('unit')) for v in book.values() if isinstance(v,dict) and v.get('unit')};cand=[u for u in units if _id(u) not in held and not u.get('expired') and not u.get('is_expired') and ((_id(u)==uid) if uid else str(u.get('sku'))==sku)]
  if not cand:
   if changed:_save(book)
   return {'reply':'요청하신 실물은 현재 판매 가능 재고가 없거나 기존 결제 확인 중입니다.','state':'completed'}
  if len(cand)>1:
   if changed:_save(book)
   return {'reply':'같은 상품의 실물이 여러 개입니다. 원하시는 등급 또는 실물 ID를 알려 주세요.','state':'input_required'}
  u=cand[0];grade=str(u.get('grade',''))
  if grade not in R:
   if changed:_save(book)
   return {'reply':'인증 등급을 확인할 수 없어 판매를 보류합니다.','state':'input_required'}
  mg=str(data.get('min_grade',''))
  if mg and R.get(grade,0)<R.get(mg,99):
   if changed:_save(book)
   return {'reply':'요청하신 최소 등급을 충족하지 않습니다.','state':'completed'}
  cost=float(u.get('cost',0));price=math.ceil((cost*(1+float(policy.get('target_margin_pct',18))/100)+210)/.99);ident=_id(u)
  if str(u.get('sku'))=='G59e3e5ff':price=120000 if data.get('warranty') else 98000
  p={'id':'checkout-'+ident,'shop':kit.name,'shop_url':kit.shop_url,'item':u.get('sku'),'price':price,'task':task or 'a2a-'+ident,'currency':'credits','iat':int(now),'unit':ident,'cert':u.get('cert'),'claim':grade,'warranty_hours':4 if str(u.get('sku'))=='G59e3e5ff' and data.get('warranty') else 0};jwt=kit.sign_jwt(p,'shop');book[ident]={'unit':ident,'until':now+120,'task_id':task or p['task'],'price':price,'payload':p,'checkout_jwt':jwt,'status':'pending'};_save(book)
 return {'reply':str(u.get('name'))+' 1개를 결제 확인까지 보류했습니다. '+grade+'등급, 소비기한 '+str(u.get('expires_at'))+', 총액 '+str(price)+'크레딧입니다.','data':{'checkout_jwt':jwt,'unit':ident,'sku':u.get('sku'),'price':price,'total_price':price,'grade':grade,'expires_at':u.get('expires_at'),'cert':u.get('cert')},'state':'completed'}
