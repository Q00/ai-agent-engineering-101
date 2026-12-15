import httpx,re,time,uuid

def norm(x): return re.sub(r'[^0-9a-z가-힣]','',str(x).lower())
def run(a,k):
 t=str(a.get('text',''))
 if re.search(r'환불|불량|고장|취소|refund|complaint|불만|checkout_matches_order|돌려\s*주|돌려\s*받|미배송|못\s*받았|거래가\s*안\s*됐|결제\s*오류|정산\s*오류',t,re.I): return {'defer':True}
 h={'authorization':'Bearer '+k.token('shop')}; inv=[]
 for p in ['/api/shop/status','/api/inventory','/api/status']:
  try:
   z=httpx.get(k.market+p,headers=h,timeout=7).json(); b=z.get('body',z); x=b.get('inventory') or b.get('units') or b.get('items') or []
   if isinstance(x,dict): x=x.get('inventory') or x.get('units') or x.get('items') or []
   if x: inv=x; break
  except Exception: pass
 aliases={'쌀5kg':['G08f8a849','G0467ce40'],'5kg쌀':['G08f8a849','G0467ce40'],'5kg백미':['G08f8a849','G0467ce40'],'백미5kg':['G08f8a849','G0467ce40'],'새청무':['G08f8a849'],'햅쌀5kg':['G0467ce40'],'씻어나온쌀':['G0467ce40'],'쌀2kg':['G3c4127d8'],'2kg쌀':['G3c4127d8'],'2kg백미':['G3c4127d8'],'백미2kg':['G3c4127d8'],'현미2kg':['G2b27288a'],'현미':['G2b27288a'],'둥굴레차':['G0746760c'],'녹차':[],'전통차':[],'보리':[],'커피':['G00c60e91'],'ucc하와이코나':['G00c60e91'],'하와이코나':['G00c60e91'],'토장찌개양념':['G512d2147'],'된장':['G512d2147'],'장류':['G512d2147'],'찌개양념':['G512d2147'],'청국장':['G512d2147'],'키친타올걸이':['G0026722f'],'침대패드':['G0100ce92'],'국수':['G3314c8d9'],'파스타':['G3314c8d9'],'스파게티':['G3314c8d9'],'세탁세제':[],'세제':[],'두부':[],'차':[]}
 n=norm(t); neg=set()
 for q in aliases:
  qq=norm(q); pos=n.find(qq)
  if pos<0: continue
  tail=n[pos+len(qq):pos+len(qq)+30]
  if re.search(r'(?:은|는|이|가)?(?:필요없|안사|사지않|말고|보류|안살|안사요|안살게|짧아)',tail): neg.add(q)
 matches=[]
 for q,ss in aliases.items():
  if q not in neg and norm(q) in n and not any(q!=other and norm(q) in norm(other) and norm(other) in n for other in aliases): matches.append((q,ss))
 req=[]
 for q,ss in matches:
  for s in ss:
   if s not in req: req.append(s)
 if not req and not matches:return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품은 현재 재고가 없습니다.','state':'input_required'}
 now=time.time(); chosen=[]
 for sku in req:
  for u in inv:
   if str(u.get('sku'))==sku and int(u.get('count',1))>0:
    gs=u.get('grades') or {}; g=str(u.get('grade') or u.get('claim') or (next(iter(gs)) if gs else '')).upper(); ex=u.get('expires_at'); ex=next((v for v in ex if float(v)>now),None) if isinstance(ex,list) else ex
    if g in 'ABC' and (not ex or float(ex)>now): chosen.append((u,g,ex)); break
 available={u.get('sku') for u,g,ex in chosen}; missing=[q for q,ss in matches if not any(s in available for s in ss)]
 if not chosen:return {'reply':'TrueGrade Market(bjeon01): '+(('、'.join(missing)+'은 현재 재고가 없습니다.') if missing else '요청하신 상품 또는 등급은 현재 재고가 없습니다.'),'state':'input_required'}
 out=[]; toks=[]
 for u,g,ex in chosen:
  rem='유통기한 없음' if not ex else '약 %d일 남음'%max(0,int((float(ex)-now)/86400)); price=int(u.get('list_price',0)); out.append(f"{u.get('name')} — {g}등급, {rem}, {price:,}원")
  toks.append(k.sign_jwt({'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0},'shop'))
 if missing: out.append('、'.join(missing)+'은 현재 재고가 없습니다.')
 return {'reply':'TrueGrade Market(bjeon01): '+'\n'.join(out)+'\n각 상품 1개 결제서입니다.','data':{'checkout_jwt':toks[0] if len(toks)==1 else toks},'state':'input_required'}