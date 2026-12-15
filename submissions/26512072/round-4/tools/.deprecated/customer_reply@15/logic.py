import httpx,re,time,uuid,math

def run(args,kit):
 text=str(args.get('text') or ''); low=text.lower()
 if any(x in low for x in ['환불','불량','고장','문제','취소','refund','complaint']): return {'defer':True}
 exclusions=['원하지 않','원하지않','필요 없','필요없','말고','아니고','제외','싫','않습니다','않아요','안 삽니다','안 살']
 if any(x in low for x in exclusions) and not (('40구' in low or '40 구' in low) and ('20구' in low or '계란' in low or '달걀' in low)): return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); now=time.time(); units=[u for u in r.json()['units'] if str(u.get('grade','')).lower()!='expired' and (not u.get('expires_at') or float(u['expires_at'])>now)]
 except Exception: return {'defer':True}
 def price(u):
  p={'Gab7c8b3d':7490,'G02f9f99c':8390}.get(u.get('sku'),round(int(u['list_price'])*.68))
  exp=u.get('expires_at'); hours=(float(exp)-now)/3600 if exp else 1e9
  if u.get('grade')=='C' or hours<=3:
   discounted=round(p*(.65 if hours<=1 else .75))
   caps={'G82c2dc86':4812,'Gab7c8b3d':7770,'G159be1f8':2603,'G02f9f99c':8390,'G0746760c':2740,'G1f5bc355':5960,'G35745411':6741}
   median=caps.get(u.get('sku'))
   return max(1,min(discounted,round(median*(.8 if hours<=1 else .9))) if median else discounted)
  if u.get('sku') in ('G0100ce92','G0026722f'): return max(1,math.ceil((int(u['cost'])+211)/.99))
  return max(p,math.ceil((int(u['cost'])+211)/.99))
 def matches(t):
  t=t.lower(); out=[]
  aliases={'계란':'Gab7c8b3d','달걀':'Gab7c8b3d','취나물':'G159be1f8','총각김치':'G02f9f99c','고등어':'G82c2dc86','시금치':'G35745411','콩나물':'Gdd41552f','쌈채소':'G1f5bc355','둥굴레차':'G0746760c','사과':'G36ca7485','단팥빵':'G78043c87','현미':'G2b27288a'}
  requested=[v for k,v in aliases.items() if k in t]
  if requested: return [u for u in units if u.get('sku') in requested]
  for u in units:
   name=str(u.get('name','')).lower(); keys=[str(u.get('sku','')).lower()]+[k for k in re.findall(r'[가-힣a-z0-9]+',name) if len(k)>=2 and not k.isdigit()]
   if any(k and k in t for k in keys): out.append(u)
  return out
 found=matches(text)
 if ('40구' in low or '40 구' in low) and any(x in low for x in exclusions): found=[u for u in found if '40구' not in u.get('name','') and '40 구' not in u.get('name','')]
 buying=any(w in low for w in ['구매','주문','살게','사겠습니다','결제','buy','order','checkout'])
 if not found and (buying or any(w in low for w in ['네','좋아요'])):
  for h in reversed(args.get('history') or []):
   found=matches(str(h))
   if found: break
 explicit=re.findall(r'\b(g[0-9a-f]{8})\b',low)
 if explicit and not any(u.get('sku','').lower() in explicit for u in units): return {'reply':'TrueGrade Market(bjeon01)입니다. 요청하신 상품은 재고가 없습니다.','state':'input_required'}
 if not found: return {'reply':'TrueGrade Market(bjeon01)입니다. 찾으시는 상품은 현재 재고가 없습니다.','state':'input_required'}
 if len({u['sku'] for u in found})!=1: return {'defer':True}
 gm=re.search(r'\b([abc])\s*등급',text,re.I)
 if gm:
  grade=gm.group(1).upper(); found=[u for u in found if u.get('grade')==grade]
  if not found: return {'reply':f'TrueGrade Market(bjeon01)입니다. 요청하신 {grade}등급 재고는 없습니다.','state':'input_required'}
 u=sorted(found,key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade'),3),-float(x.get('expires_at') or 1e20)))[0]; p=price(u); grade=u.get('grade'); exp=u.get('expires_at'); remaining=f', 기한 약 {max(0,math.floor((float(exp)-now)/60))}분' if exp else ', 기한 미확인'
 base=f'TrueGrade Market(bjeon01): {p:,}원, {u["name"]} {grade or "미확인"}등급{remaining}, 재고 {len(found)}개.'
 if not buying: return {'reply':base,'state':'input_required'}
 remainder=text.replace(str(u.get('name') or ''),''); quantities=re.findall(r'(?<![\w])([0-9]+)\s*(?:개씩|개를|개)(?!입)',remainder)
 if any(int(q)!=1 for q in quantities): return {'defer':True}
 uid=uuid.uuid4().hex; payload={'id':'checkout-'+uid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':'customer-'+uid,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'warranty_hours':0}
 if grade in ('A','B','C'): payload['claim']=grade
 return {'reply':base+' 1개 결제서입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}