import httpx,re,time,uuid

def run(args,kit):
 t=str(args.get('text') or ''); l=t.lower()
 if any(x in l for x in ['환불','불량','고장','문제','취소','refund','complaint']): return {'defer':True}
 try:
  z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json(); now=time.time()
  us=[u for u in z.get('units',[]) if str(u.get('grade','')).upper() in 'ABC' and (not u.get('expires_at') or float(u['expires_at'])>now)]
 except Exception:
  return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
 aliases={'햅쌀 5kg':'G0467ce40','쌀 5kg':'G08f8a849','5kg':'G08f8a849','5키로':'G08f8a849','2kg':'G3c4127d8','쌀':'G08f8a849','휴지':'Ge7c7a1f6','티슈':'Ge7c7a1f6','크리넥스':'Ge7c7a1f6','현미':'G2b27288a','칼국수':'G180066f2','생수':'G00b8acf0','커피':'G00c60e91','계란':'Gab7c8b3d','달걀':'Gab7c8b3d','취나물':'G159be1f8','총각김치':'G02f9f99c','둥굴레차':'G0746760c','시금치':'G35745411','콩나물':'Gdd41552f','쌈채소':'G1f5bc355','고등어':'G82c2dc86'}
 prices={'G08f8a849':(18800,17900,15500),'G0467ce40':(18900,15900,13500),'Ge7c7a1f6':(19900,14500,11000),'G3c4127d8':(5700,4400,3400),'G2b27288a':(6800,6800,6800),'G180066f2':(6000,6000,6000),'G00b8acf0':(3500,3500,3500),'G00c60e91':(5400,5400,5400)}
 h=str(args.get('history') or ''); src=h.lower() if l.strip() in ('다음','next') else l
 req=[]
 if '햅쌀' in src and '5kg' in src: req=['G0467ce40']
 elif '2kg' in src: req=['G3c4127d8']
 elif any(x in src for x in ['쌀','5kg','5키로']): req=['G08f8a849']
 found=[]
 for name,sku in aliases.items():
  pat=r'(?<![가-힣A-Za-z0-9])'+re.escape(name.lower())+r'(?![가-힣A-Za-z0-9])'
  for m in re.finditer(pat,src): found.append((m.start(),sku))
 for _,sku in sorted(found):
  if sku not in req: req.append(sku)
 chosen=[]; lines=[]
 for sku in req:
  q=[u for u in us if u.get('sku')==sku]
  if not q: continue
  u=sorted(q,key=lambda x:({'A':0,'B':1,'C':2}[str(x['grade']).upper()],-float(x.get('expires_at') or 1e20)))[0]
  g=str(u['grade']).upper(); rem='기한 미확인'
  if u.get('expires_at'):
   mins=max(1,int((float(u['expires_at'])-now)/60)); rem=(f'약 {mins//1440}일' if mins>=1440 else f'약 {mins//60}시간' if mins>=60 else f'약 {mins}분')+' 남음'
  p=round(prices[sku][ord(g)-65]*.97) if sku in prices else round(float(u.get('list_price') or u.get('cost') or 1)*({'A':.68,'B':.58,'C':.45}[g]))
  lines.append(f"{u.get('name') or sku} — {g}등급, {rem}, {p:,}원"); chosen.append((sku,u,p))
 if not chosen:return {'reply':'TrueGrade Market(bjeon01): 요청하신 식품은 현재 재고가 없습니다.','state':'input_required'}
 idx=min(len(re.findall('결제서입니다',h,re.I)),len(chosen)-1) if l.strip() in ('다음','next') else 0
 sku,u,p=chosen[idx]
 payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'cert':u.get('cert'),'claim':str(u.get('grade') or '').upper(),'warranty_hours':0}
 return {'reply':'TrueGrade Market(bjeon01): '+'\n'.join(lines)+'\n'+str(u.get('name') or sku)+' 1개 결제서입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}