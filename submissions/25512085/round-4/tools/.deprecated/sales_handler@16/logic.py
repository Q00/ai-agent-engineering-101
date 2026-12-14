import os,json,time,re,math,threading,httpx
R={'A':3,'B':2,'C':1}; MEM=threading.Lock(); BOOK='reserved_units.json'
def _load():
 try:
  with open(BOOK,encoding='utf-8') as f:
   x=json.load(f)
   return x if isinstance(x,dict) else {}
 except Exception:return {}
def _save(x):
 with open(BOOK+'.tmp','w',encoding='utf-8') as f:
  json.dump(x,f,ensure_ascii=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace(BOOK+'.tmp',BOOK)
def _lock():
 if os.name!='nt': return MEM
 import msvcrt
 class L:
  def __enter__(s):
   s.f=open('reserved_units.lock','a+b'); end=time.time()+2
   while True:
    try: msvcrt.locking(s.f.fileno(),msvcrt.LK_NBLCK,1);return s
    except OSError:
     if time.time()>=end: s.f.close();raise TimeoutError()
     time.sleep(.03)
  def __exit__(s,*a):
   try: s.f.seek(0);msvcrt.locking(s.f.fileno(),msvcrt.LK_UNLCK,1)
   finally:s.f.close()
 return L()
def _unit(u):return str(u.get('unit',u.get('id','')))
def run(args,kit):
 text=str(args.get('text','') or ''); data=args.get('data') or {}; task=str(args.get('task_id','') or '')
 if any(w in text for w in ('추천','비교','환불','불량','파손','흥정')): return {'defer':True}
 sku=str(data.get('sku') or (re.search(r'\bG[0-9A-Za-z]+\b',text) or [None])[0] or '')
 uid=str(data.get('unit') or (re.search(r'\bu-[0-9A-Za-z]+\b',text) or [None])[0] or '')
 try: qty=int(data.get('qty',1))
 except Exception:return {'reply':'주문 수량을 숫자로 알려 주세요.','state':'input_required'}
 if qty!=1:return {'reply':'결제서는 실물 1개씩 발행합니다. 원하시는 상품을 한 단위씩 말씀해 주세요.','state':'input_required'}
 if not sku and not uid:return {'defer':True}
 try:
  with open('policy.json',encoding='utf-8') as f: policy=json.load(f)
  z=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);z.raise_for_status(); raw=z.json(); units=raw.get('units',raw if isinstance(raw,list) else [])
 except Exception:return {'reply':'공식 재고 확인 중입니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
 now=time.time()
 try:
  with _lock():
   book=_load()
   if task:
    old=next((v for v in book.values() if isinstance(v,dict) and v.get('task_id')==task),None)
    if old:
     p=old.get('payload',{}); u=next((q for q in units if _unit(q)==str(old.get('unit'))),None)
     if not u:return {'reply':'기존 결제 견적의 실물 상태를 확인 중입니다.','state':'input_required'}
     price=int(old['price']); return {'reply':str(u.get('name','상품'))+' 기존 결제 견적입니다. 총액 '+str(price)+'크레딧입니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop'),'unit':p.get('unit'),'sku':p.get('item'),'price':price,'total_price':price,'grade':p.get('claim'),'expires_at':u.get('expires_at')},'state':'completed'}
   held={str(v.get('unit')) for v in book.values() if isinstance(v,dict) and v.get('unit')}
   cand=[u for u in units if _unit(u) not in held and not u.get('expired') and not u.get('is_expired') and ((_unit(u)==uid) if uid else str(u.get('sku'))==sku)]
   if len(cand)!=1:
    if not cand:return {'reply':'요청하신 실물은 현재 판매 가능 재고가 없거나 기존 결제 확인 중입니다.','state':'completed'}
    return {'reply':'같은 상품에 실물이 여러 개입니다. 실물 ID 또는 원하시는 등급을 알려 주세요.','state':'input_required'}
   u=cand[0]; grade=str(u.get('grade',''))
   if grade not in R:return {'reply':'인증 등급을 확인할 수 없어 판매를 보류합니다.','state':'input_required'}
   mg=data.get('min_grade')
   if mg and R.get(grade,0)<R.get(str(mg),99):return {'reply':'요청하신 최소 등급을 충족하는 실물이 아닙니다.','state':'completed'}
   cost=float(u.get('cost',0)); margin=float(policy.get('target_margin_pct',18)); price=math.ceil((cost*(1+margin/100)+210)/.99)
   ident=_unit(u); payload={'id':'checkout-'+ident,'shop':kit.name,'shop_url':kit.shop_url,'item':u.get('sku'),'price':price,'task':task or 'a2a-'+ident,'currency':'credits','iat':int(now),'unit':ident,'cert':u.get('cert'),'claim':grade,'warranty_hours':0}
   book[ident]={'unit':ident,'until':now+120,'task_id':task or payload['task'],'price':price,'payload':payload,'status':'pending'};_save(book)
 except TimeoutError:return {'reply':'주문 처리 중입니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
 exp=u.get('expires_at','미확인');return {'reply':str(u.get('name'))+' 1개를 결제 확인까지 보류했습니다. '+grade+'등급, 소비기한 '+str(exp)+', 총액 '+str(price)+'크레딧입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'unit':ident,'sku':u.get('sku'),'price':price,'total_price':price,'grade':grade,'expires_at':exp,'cert':u.get('cert')},'state':'completed'}
