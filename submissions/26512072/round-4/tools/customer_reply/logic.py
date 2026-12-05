import httpx,re,time,uuid

def run(a,k):
 t=str(a.get('text','')); low=t.lower()
 if any(x in low for x in ['환불','불량','고장','취소','refund','complaint','불만']): return {'defer':True}
 try:
  inv=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=5).json()
  units=[u for u in inv.get('units',[]) if str(u.get('grade','')).upper() in 'ABC' and (not u.get('expires_at') or float(u['expires_at'])>time.time())]
 except Exception:
  return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
 maps=[('햅쌀 씻어나온쌀 5kg','G0467ce40'),('씻어나온쌀 5kg','G0467ce40'),('새청무 쌀 5kg','G08f8a849'),('쌀 2kg','G3c4127d8'),('생삼겹살','G6e208aec'),('삼겹살','G6e208aec'),('유기농 허브차','G11a4a7fe'),('허브차','G11a4a7fe'),('둥굴레차','G0746760c'),('침대패드','G0100ce92'),('키친타올 걸이','G0026722f'),('티슈','Ge7c7a1f6'),('휴지','Ge7c7a1f6')]
 if '드립백' in low or '세탁세제' in low or '치약' in low or '칫솔' in low: requested=[]
 else:
  requested=[]
  for name,sku in maps:
   if name in low and sku not in requested: requested.append(sku)
  if '씻어나온' in low: requested=[x for x in requested if x!='G08f8a849']
 grade_req=set(x.upper() for x in re.findall(r'(?<![A-Za-z])([ABC])\s*등급',t,re.I))
 reject_c=bool(re.search(r'C\s*등급?[^.\n]{0,20}(?:안|싫|제외|사지)',t,re.I))
 candidates=[]
 for sku in requested:
  us=[u for u in units if u.get('sku')==sku]
  if grade_req: us=[u for u in us if str(u.get('grade','')).upper() in grade_req]
  if reject_c: us=[u for u in us if str(u.get('grade','')).upper()!='C']
  if us: candidates.append(sorted(us,key=lambda u:float(u.get('expires_at') or 1e30))[0])
 if not candidates: return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품 또는 등급은 현재 재고가 없습니다.','state':'input_required'}
 u=candidates[0]; now=time.time(); g=str(u.get('grade')).upper(); exp=u.get('expires_at')
 rem='유통기한 없음' if not exp else ('약 %d일 남음'%max(0,int((float(exp)-now)/86400)) if float(exp)-now>=86400 else '약 %d시간 남음'%max(1,int((float(exp)-now)/3600)))
 price=round(int(u.get('list_price') or 0)*(0.9 if g=='B' else 0.75 if g=='C' else 1))
 line=f"{u.get('name')} — {g}등급, {rem}, {price:,}원"
 pay={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u.get('sku'),'price':price,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0}
 return {'reply':'TrueGrade Market(bjeon01): '+line+'\n'+u.get('name','')+' 1개 결제서입니다.','data':{'checkout_jwt':k.sign_jwt(pay,'shop')},'state':'input_required'}