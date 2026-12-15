import httpx,re,time,uuid,math,copy

def run(args,kit):
 text=str(args.get('text') or ''); low=text.lower()
 if any(x in low for x in ['환불','불량','고장','문제','취소','refund','complaint']): return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status()
  now=time.time(); units=[u for u in r.json().get('units',[]) if str(u.get('grade','')).upper() in ('A','B','C') and (not u.get('expires_at') or float(u['expires_at'])>now)]
 except Exception: return {'defer':True}
 aliases={'계란':'Gab7c8b3d','달걀':'Gab7c8b3d','취나물':'G159be1f8','총각김치':'G02f9f99c','둥굴레차':'G0746760c','시금치':'G35745411','콩나물':'Gdd41552','쌈채소':'G1f5bc355','두부':'G0100ce92','애호박':'G0f6d7b2a'}
 requested=[sku for k,sku in aliases.items() if k in low]
 exclude=['원하지 않','원하지않','필요 없','필요없','말고','아니고','제외','싫']
 if requested: found=[u for u in units if u.get('sku') in requested]
 else:
  found=[u for u in units if any(w in low for w in re.findall(r'[가-힣]{2,}',str(u.get('name',''))))]
 if not found:
  return {'reply':'TrueGrade Market(bjeon01)입니다. 요청하신 조건에 맞는 재고가 없습니다.','state':'input_required'}
 if len({u.get('sku') for u in found})!=1: return {'defer':True}
 gm=re.search(r'([ABC])\s*등급',text,re.I)
 if gm:
  found=[u for u in found if str(u.get('grade','')).upper()==gm.group(1).upper()]
  if not found: return {'reply':'TrueGrade Market(bjeon01)입니다. 요청하신 등급 재고가 없습니다.','state':'input_required'}
 u=sorted(found,key=lambda x:({'A':0,'B':1,'C':2}.get(str(x.get('grade')).upper(),9),-float(x.get('expires_at') or 1e20)))[0]
 p={'Gab7c8b3d':7490,'G159be1f8':2686,'G02f9f99c':8390,'G0746760c':3114}.get(u.get('sku'),max(1,round(int(u.get('list_price') or u.get('cost') or 1)*.68)))
 exp=u.get('expires_at'); rem=f'약 {max(0,math.floor((float(exp)-now)/60))}분 남음' if exp else '기한 미확인'
 base=f'TrueGrade Market(bjeon01): {u.get("name")} {u.get("grade")}등급, {rem}, {p:,}원, 재고 {len(found)}개.'
 buying=any(w in low for w in ['구매','주문','살게','사겠습니다','결제','buy','order'])
 if not buying: return {'reply':base,'state':'input_required'}
 cert=u.get('cert'); inner=cert.get('cert',{}) if isinstance(cert,dict) else {}
 if not cert or str(inner.get('grade','')).upper()!=str(u.get('grade','')).upper():
  return {'reply':base+' 인증서의 등급 정보가 일치하지 않아 결제서는 발급하지 않았습니다. 확인 후 다시 안내하겠습니다.','state':'input_required'}
 uid=uuid.uuid4().hex; payload={'id':'checkout-'+uid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':'customer-'+uid,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':cert,'claim':u['grade'],'warranty_hours':0}
 return {'reply':base+' 1개 결제서입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}