import httpx,re,time,uuid

def norm(s): return re.sub(r'\\s+','',str(s).lower())

def run(a,k):
 t=str(a.get('text','')); low=t.lower()
 if any(x in low for x in ['환불','불량','고장','취소','refund','complaint','불만']): return {'defer':True}
 try:
  inv=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=5).json()
  units=[u for u in inv.get('units',[]) if str(u.get('grade','')).upper() in 'ABC' and (not u.get('expires_at') or float(u['expires_at'])>time.time())]
 except Exception:
  return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
 n=norm(t)
 maps=[('햅쌀씻어나온쌀5kg','G0467ce40'),('씻어나온쌀5kg','G0467ce40'),('새청무쌀5kg','G08f8a849'),('쌀2kg','G3c4127d8'),('생삼겹살','G6e208aec'),('삼겹살','G6e208aec'),('유기농허브차','G11a4a7fe'),('허브차','G11a4a7fe'),('둥굴레차','G0746760c'),('침대패드','G0100ce92'),('키친타올걸이','G0026722f'),('티슈','Ge7c7a1f6'),('휴지','Ge7c7a1f6'),('고구마스틱','G010b96aa'),('커피','G00c60e91'),('된장','G512d2147'),('스파게티','G3314c8d9'),('현미','G2b27288a')]
 requested=[]
 for name,sku in maps:
  if name in n and sku not in requested: requested.append(sku)
 if any(x in n for x in ['드립백','세탁세제','치약','칫솔','계란','두부','생선','보리차']): requested=[]
 if '씻어나온쌀' in n: requested=[x for x in requested if x!='G08f8a849']
 grade_req=set(x.upper() for x in re.findall(r'(?<![A-Za-z])([ABC])\\s*등급',t,re.I))
 reject_c=bool(re.search(r'C\\s*등급?[^.\\n]{0,20}(?:안|싫|제외|사지)',t,re.I))
 chosen=[]
 for sku in requested:
  us=[u for u in units if u.get('sku')==sku]
  if grade_req: us=[u for u in us if str(u.get('grade','')).upper() in grade_req]
  if reject_c: us=[u for u in us if str(u.get('grade','')).upper()!='C']
  if us: chosen.append(sorted(us,key=lambda u:float(u.get('expires_at') or 1e30))[0])
 if not requested or len(chosen)!=len(requested): return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품 또는 등급은 현재 재고가 없습니다.','state':'input_required'}
 now=time.time(); lines=[]; data=[]
 for u in chosen:
  g=str(u.get('grade')).upper(); exp=u.get('expires_at')
  rem='유통기한 없음' if not exp else ('약 %d일 남음'%max(0,int((float(exp)-now)/86400)) if float(exp)-now>=86400 else '약 %d시간 남음'%max(1,int((float(exp)-now)/3600)))
  price=round(int(u.get('list_price') or 0)*(0.9 if g=='B' else 0.75 if g=='C' else 1))
  lines.append(f"{u.get('name')} — {g}등급, {rem}, {price:,}원")
  pay={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u.get('sku'),'price':price,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0}
  data.append(k.sign_jwt(pay,'shop'))
 return {'reply':'TrueGrade Market(bjeon01): '+'\\n'.join(lines)+'\\n각 상품 1개 결제서입니다.','data':{'checkout_jwt':data[0] if len(data)==1 else data},'state':'input_required'}