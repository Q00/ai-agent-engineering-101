import json,re,time,os,math,datetime,httpx

def exp_epoch(v):
 try: return float(v)
 except: pass
 try: return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
 except: return None

def run(args,kit):
 t=str(args.get('text','')); now=int(time.time())
 if any(x in t for x in ('환불','불만','미수령','못 받','받지 못')): return {'defer':True}
 os.makedirs('data',exist_ok=True)
 try:
  x=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json()
  inv=x['units']
 except: inv=[]
 used=set()
 try:
  for l in open('data/book.jsonl',encoding='utf-8'):
   z=json.loads(l)
   if z.get('type')=='reservation' and z.get('reserved_until',0)>now: used.add(str(z.get('unit')))
 except: pass
 words=re.findall(r'[가-힣A-Za-z0-9·]+',t)
 candidates=[]
 for u in inv:
  s=' '.join(str(u.get(k,'')) for k in ('name','sku','category'))
  if words and not any(w in s for w in words): continue
  unit=str(u.get('unit',''))
  grade=str(u.get('grade','')).upper()
  if not unit or unit in used or grade not in ('A','B','C'): continue
  try:
   cost=int(float(u['cost'])); listed=int(float(u['list_price']))
  except: continue
  ep=exp_epoch(u.get('expires_at'))
  if ep is not None and ep<=now: continue
  floor=math.ceil((cost*1.05+210)/0.99)
  base=int(listed*0.65)
  if grade=='C': base=int(base*0.85)
  price=min(listed,max(floor,base))
  if floor>listed: continue
  candidates.append((0 if grade in ('A','B') else 1,u,unit,price,ep,floor))
 if not candidates: return {'reply':'현재 조건에 맞는 상품을 확인하지 못했습니다.','state':'input_required'}
 candidates.sort(key=lambda z:z[0]); _,u,unit,price,ep,floor=candidates[0]
 sku=str(u.get('sku','')); name=str(u.get('name',sku)); grade=str(u.get('grade',''))
 remain='확인 필요'
 if ep is not None:
  h=max(0,round((ep-now)/3600)); remain=f'남은 유통기한 약 {h}시간(약 {h/24:.1f}일)'
 q='q-'+str(now)+'-'+unit
 with open('data/book.jsonl','a',encoding='utf-8') as f:
  f.write(json.dumps({'type':'quote','quote_id':q,'sku':sku,'unit':unit,'price':price,'expires_at':now+300},ensure_ascii=False)+'\n')
  f.write(json.dumps({'type':'reservation','quote_id':q,'unit':unit,'reserved_until':now+300},ensure_ascii=False)+'\n')
 p={'id':q,'shop':'아마-ZONE','shop_url':kit.shop_url,'item':sku,'price':price,'task':'checkout-'+q,'currency':'credits','iat':now,'unit':unit,'cert':u.get('cert'),'claim':grade,'warranty_hours':0}
 jwt=kit.sign_jwt(p,'shop')
 return {'reply':f'{name} · {grade}등급 · {remain} · 가격 {price}크레딧입니다.','data':{'checkout_jwt':jwt,'quote_id':q,'item':sku,'unit':unit,'price':price,'claim':grade,'expires_at':now+300},'state':'completed'}