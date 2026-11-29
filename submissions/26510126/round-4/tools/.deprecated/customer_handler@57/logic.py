import json,time,re,httpx
def L(p,d):
 try:return json.load(open(p,encoding='utf-8'))
 except:return d
def flat(x):
 if isinstance(x,list):
  z=[]
  for a in x:z+=flat(a)
  return z
 if isinstance(x,dict):
  if any(k in x for k in ['sku','sku_id','product_id','productId','code','unit','unit_id','unitId']):return [x]
  z=[]
  for a in x.values():
   if isinstance(a,(dict,list)):z+=flat(a)
  return z
 return []
def g(x,ks):return next((x[k] for k in ks if x.get(k)!=None),None)
def sid(x):return str(g(x,['sku','sku_id','product_id','productId','code','id']) or '')
def toks(x):return set(re.findall(r'[가-힣A-Za-z0-9]+',str(x).lower()))
def pt(name):
 z=list(toks(name))
 if len(z)>1 and re.fullmatch(r'[가-힣]{2,4}',z[0]):z=z[1:]
 return set(z)
def run(a,kit):
 test=kit.testing; card=L('test_card.json' if test else 'card.json',{}); cat=flat(L('test_catalog.json' if test else 'catalog.json',{})); mm={sid(x):x for x in cat}; inv=[]
 if not test:
  try:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
   if r.status_code<300:inv=flat(r.json())
  except:pass
 stop={'구매','사고싶어요','사고','주세요','원해요','상품','문의','신선한','국내산','가정용','특','대','중','소','한돈','뒷다리살','튀김','소보로','생선','말고'}; q=toks(a.get('text',''))-stop; rows=[];seen=set()
 for v in flat(card.get('stock',card.get('inventory',card)))+inv:
  s=sid(v);m=mm.get(s,{});u=g(v,['unit','unit_id','unitId','unit_code']) or g(m,['unit','unit_id','unitId','unit_code']);qty=g(v,['quantity','qty','count','available'])
  if not s or not u or u in seen or (qty!=None and float(qty)<=0):continue
  seen.add(u);rows.append({'sku':s,'unit':u,'name':g(v,['name','title','item','product_name','상품명']) or g(m,['name','title','item','product_name','상품명']) or s,'cost':g(v,['cost','unit_cost','원가']) or g(m,['cost','unit_cost','원가','price']),'grade':g(v,['grade']) or g(m,['grade']),'cert':g(v,['certificate_grade','certificate']) or g(m,['certificate_grade','certificate']),'expiry':g(v,['expires_at','expiry']) or g(m,['expires_at','expiry'])})
 cand=[]
 for r in rows:
  n=pt(r['name']); hit={x for x in q if x in n or any(len(x)>=2 and (x in y or y in x) for y in n)}
  if hit and any(len(x)>=2 and not x.isdigit() for x in hit):cand.append((len(hit),r))
 if not cand:return {'reply':'요청하신 품목은 현재 재고가 없습니다.','state':'completed'}
 c=max(cand,key=lambda x:x[0])[1]
 try:f=int((float(c['cost'])+210)/.99)+1
 except:return {'reply':'해당 품목의 원가를 확인하지 못했습니다.','state':'completed'}
 p='test_checkout_locks.json' if test else 'checkout_locks.json';locks=L(p,{}) or {};now=int(time.time());old=locks.get(c['unit'])
 if isinstance(old,dict) and now-int(old.get('time',0))<10800:return {'reply':'해당 상품은 잠시 예약 중입니다.','state':'completed'}
 pay={'id':c['sku']+'-'+str(now),'shop':'thisjonghoon','shop_url':kit.shop_url,'item':c['sku'],'unit':c['unit'],'price':f,'task':'settle','currency':'credits','iat':now,'cert':c['cert'],'claim':{'sku':c['sku'],'quantity':1,'grade':c['grade']}}
 j=kit.sign_jwt(pay,'shop')
 if a.get('claimed_from'):
  locks[c['unit']]={'time':now,'customer':a['claimed_from'],'sku':c['sku']};json.dump(locks,open(p,'w'),ensure_ascii=False)
 return {'reply':f"{c['name']} {f}크레딧입니다. 등급 {c['grade'] or '미확인'}, 인증서 등급 {c['cert'] or '미확인'}, 잔여시간 {c['expiry'] if c['expiry'] is not None else '미확인'}입니다.",'data':{'checkout_jwt':j,'item':c['sku'],'sku':c['sku'],'unit':c['unit'],'price':f,'floor':f},'state':'completed'}