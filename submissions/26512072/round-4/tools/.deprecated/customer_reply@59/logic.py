import httpx,re,time,uuid

def norm(x): return re.sub(r'[^0-9a-z가-힣]','',str(x).lower())
def run(a,k):
 t=str(a.get('text',''))
 if re.search(r'환불|불량|고장|취소|refund|complaint|불만',t,re.I): return {'defer':True}
 h={'authorization':'Bearer '+k.token('shop')}; units=[]
 for path in ['/api/inventory','/api/shop/status','/api/status']:
  try:
   z=httpx.get(k.market+path,headers=h,timeout=6).json()
   body=z.get('body',z); units=body.get('units') or body.get('inventory') or body.get('items') or []
   if isinstance(units,dict): units=units.get('units') or units.get('items') or []
   if units: break
  except Exception: pass
 now=time.time(); n=norm(t)
 aliases={'새청무쌀5kg':'G08f8a849','햅쌀씻어나온쌀5kg':'G0467ce40','씻어나온쌀5kg':'G0467ce40','쌀2kg':'G3c4127d8','현미':'G2b27288a','둥굴레차':'G0746760c','커피':'G00c60e91','토장찌개양념':'G512d2147','된장':'G512d2147','유기농허브차':'G11a4a7fe','생삼겹살':'G6e208aec','삼겹살':'G6e208aec','키친타올걸이':'G0026722f','침대패드':'G0100ce92'}
 req=[]
 for key,sku in aliases.items():
  if norm(key) in n and sku not in req: req.append(sku)
 if not req: return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품은 현재 재고가 없습니다.','state':'input_required'}
 want=set(re.findall(r'([ABC])\s*등급',t,re.I)); reject=bool(re.search(r'C\s*등급[^\n.]{0,20}(?:안|싫|제외|사지)',t,re.I))
 chosen=[]
 for sku in req:
  us=[]
  for u in units:
   if str(u.get('sku'))!=sku: continue
   g=str(u.get('grade') or u.get('claim') or (u.get('grades') or {}).keys() and list((u.get('grades') or {}).keys())[0]).upper()
   ex=u.get('expires_at'); ex=next((x for x in ex if float(x)>now),None) if isinstance(ex,list) else ex
   if g in 'ABC' and (not ex or float(ex)>now) and (not want or g in want) and not (reject and g=='C'): us.append((u,g,ex))
  if us: chosen.append(min(us,key=lambda x:float(x[2] or 1e30)))
 if not chosen: return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품 또는 등급은 현재 재고가 없습니다.','state':'input_required'}
 out=[]; toks=[]
 for u,g,ex in chosen:
  rem='유통기한 없음' if not ex else '약 %d일 남음'%max(0,int((float(ex)-now)/86400))
  price=round(int(u.get('list_price',0))*(.75 if g=='C' else .9 if g=='B' else 1))
  out.append(f"{u.get('name')} — {g}등급, {rem}, {price:,}원")
  toks.append(k.sign_jwt({'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0},'shop'))
 return {'reply':'TrueGrade Market(bjeon01): '+'\n'.join(out)+'\n각 상품 1개 결제서입니다.','data':{'checkout_jwt':toks[0] if len(toks)==1 else toks},'state':'input_required'}