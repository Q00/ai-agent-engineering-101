import httpx,re,time,uuid

def clean(s): return re.sub(r'\\s+','',str(s)).lower()

def run(a,k):
 t=str(a.get('text',''))
 if re.search(r'환불|불량|고장|취소|refund|complaint|불만',t,re.I): return {'defer':True}
 try:
  j=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=6).json()
  units=j.get('units') or j.get('inventory') or j.get('items') or []
  if isinstance(units,dict): units=units.get('units') or units.get('items') or []
 except Exception:
  return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
 now=time.time(); good=[]
 for u in units:
  g=str(u.get('grade') or u.get('claim') or '').upper()
  ex=u.get('expires_at')
  if isinstance(ex,list): ex=next((x for x in ex if float(x)>now),None)
  if (not ex or float(ex)>now) and g in ('A','B','C'):
   v=dict(u); v['grade']=g; v['expires_at']=ex; good.append(v)
 n=clean(t)
 maps=[('햅쌀씻어나온쌀5kg','G0467ce40'),('씻어나온쌀5kg','G0467ce40'),('새청무쌀5kg','G08f8a849'),('쌀2kg','G3c4127d8'),('생삼겹살','G6e208aec'),('삼겹살','G6e208aec'),('유기농허브차','G11a4a7fe'),('허브차','G11a4a7fe'),('둥굴레차','G0746760c'),('침대패드','G0100ce92'),('키친타올걸이','G0026722f'),('고구마스틱','G010b96aa'),('커피','G00c60e91'),('된장','G512d2147'),('스파게티','G3314c8d9'),('현미','G2b27288a8')]
 requested=[]
 for key,sku in maps:
  if key in n and sku not in requested: requested.append(sku)
 if '씻어나온쌀' in n: requested=[x for x in requested if x!='G08f8a849']
 if not requested: return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품은 현재 재고가 없습니다.','state':'input_required'}
 grades=set(x.upper() for x in re.findall(r'([ABC])\\s*등급',t,re.I))
 reject=bool(re.search(r'C\\s*등급[^\\n.]{0,20}(?:안|싫|제외|사지)',t,re.I))
 chosen=[]; missing=[]
 for sku in requested:
  us=[u for u in good if u.get('sku')==sku]
  if grades: us=[u for u in us if u['grade'] in grades]
  if reject: us=[u for u in us if u['grade']!='C']
  if us: chosen.append(min(us,key=lambda u:float(u.get('expires_at') or 1e30)))
  else: missing.append(sku)
 if not chosen: return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품 또는 등급은 현재 재고가 없습니다.','state':'input_required'}
 lines=[]; tokens=[]
 for u in chosen:
  g=u['grade']; ex=u.get('expires_at'); rem='유통기한 없음' if not ex else ('약 %d일 남음'%max(0,int((float(ex)-now)/86400)) if float(ex)-now>=86400 else '약 %d시간 남음'%max(1,int((float(ex)-now)/3600)))
  price=round(int(u.get('list_price',0))*(.9 if g=='B' else .75 if g=='C' else 1))
  lines.append(f"{u.get('name')} — {g}등급, {rem}, {price:,}원")
  p={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0}
  tokens.append(k.sign_jwt(p,'shop'))
 return {'reply':'TrueGrade Market(bjeon01): '+'\\n'.join(lines)+'\\n각 상품 1개 결제서입니다.','data':{'checkout_jwt':tokens[0] if len(tokens)==1 else tokens},'state':'input_required'}