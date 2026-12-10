import httpx,re,time,uuid

def norm(x): return re.sub(r'[^0-9a-z가-힣]','',str(x).lower())
def run(a,k):
 t=str(a.get('text',''))
 if re.search(r'환불|불량|고장|취소|refund|complaint|불만',t,re.I): return {'defer':True}
 h={'authorization':'Bearer '+k.token('shop')}; inv=[]
 for p in ['/api/shop/status','/api/inventory','/api/status']:
  try:
   z=httpx.get(k.market+p,headers=h,timeout=7).json(); b=z.get('body',z); x=b.get('inventory') or b.get('units') or b.get('items') or []
   if isinstance(x,dict): x=x.get('inventory') or x.get('units') or x.get('items') or []
   if x: inv=x; break
  except Exception: pass
 n=norm(t)
 aliases={'쌀5kg':['G08f8a849','G0467ce40'],'5kg백미':['G08f8a849','G0467ce40'],'새청무':['G08f8a849'],'햅쌀5kg':['G0467ce40'],'씻어나온쌀':['G0467ce40'],'쌀2kg':['G3c4127d8'],'현미2kg':['G2b27288a'],'현미':['G2b27288a'],'둥굴레차':['G0746760c'],'녹차':[],'전통차':[],'보리':[],'커피':['G00c60e91'],'토장찌개양념':['G512d2147'],'된장':['G512d2147'],'장류':['G512d2147'],'찌개용장류':['G512d2147'],'찌개장류':['G512d2147'],'찌개양념':['G512d2147'],'청국장':['G512d2147'],'키친타올걸이':['G0026722f'],'침대패드':['G0100ce92']}
 neg=[]
 for q in aliases:
  qq=norm(q)
  if qq not in n: continue
  pos=n.find(qq)
  tail=n[pos+len(qq):pos+len(qq)+12]
  if re.match(r'(?:은|는|이|가)?(?:필요없|안사|사지않|말고)',tail): neg.append(q)
 req=[]
 for q,ss in aliases.items():
  if q not in neg and norm(q) in n:
   for s in ss:
    if s not in req: req.append(s)
 if not req:return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품은 현재 재고가 없습니다.','state':'input_required'}
 now=time.time(); chosen=[]
 for sku in req:
  for u in inv:
   if str(u.get('sku'))!=sku or int(u.get('count',1))<1: continue
   gs=u.get('grades') or {}; g=str(u.get('grade') or u.get('claim') or (next(iter(gs)) if gs else '')).upper(); ex=u.get('expires_at'); ex=next((v for v in ex if float(v)>now),None) if isinstance(ex,list) else ex
   if g in 'ABC' and (not ex or float(ex)>now): chosen.append((u,g,ex)); break
 if not chosen:return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품 또는 등급은 현재 재고가 없습니다.','state':'input_required'}
 out=[]; toks=[]
 for u,g,ex in chosen:
  rem='유통기한 없음' if not ex else '약 %d일 남음'%max(0,int((float(ex)-now)/86400)); price=round(int(u.get('list_price',0))*(.75 if g=='C' else .9 if g=='B' else 1)); out.append(f"{u.get('name')} — {g}등급, {rem}, {price:,}원")
  toks.append(k.sign_jwt({'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0},'shop'))
 return {'reply':'TrueGrade Market(bjeon01): '+'\\n'.join(out)+'\\n각 상품 1개 결제서입니다.','data':{'checkout_jwt':toks[0] if len(toks)==1 else toks},'state':'input_required'}