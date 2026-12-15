import httpx,re,time,uuid,statistics

def norm(s): return re.sub(r'[^0-9a-z가-힣]','',str(s).lower())
def run(a,k):
 t=str(a.get('text','')); hist=a.get('history') or []
 if re.search(r'환불|불량|고장|취소|refund|complaint|불만|checkout_matches_order|돌려\s*주|돌려\s*받|미배송|못\s*받았|거래가\s*안\s*됐|결제\s*오류|정산\s*오류',t,re.I): return {'defer':True}
 h={'authorization':'Bearer '+k.token('shop')}; now=time.time()
 try:
  r=httpx.get(k.market+'/api/inventory',headers=h,timeout=8); r.raise_for_status(); inv=r.json().get('units',[])
 except Exception: return {'reply':'재고를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
 aliases={'쌀5kg':['G08f8a849','G0467ce40'],'5kg쌀':['G08f8a849','G0467ce40'],'5kg백미':['G08f8a849','G0467ce40'],'백미5kg':['G08f8a849','G0467ce40'],'새청무':['G08f8a849'],'햅쌀5kg':['G0467ce40'],'씻어나온쌀':['G0467ce40'],'쌀2kg':['G3c4127d8'],'2kg쌀':['G3c4127d8'],'2kg백미':['G3c4127d8'],'백미2kg':['G3c4127d8'],'현미2kg':['G2b27288a'],'현미':['G2b27288a'],'둥굴레차':['G0746760c'],'녹차':[],'전통차':[],'보리':[],'커피':['G00c60e91'],'ucc하와이코나':['G00c60e91'],'하와이코나':['G00c60e91'],'토장찌개양념':['G512d2147'],'된장':['G512d2147'],'장류':['G512d2147'],'찌개양념':['G512d2147'],'청국장':['G512d2147'],'키친타올걸이':['G0026722f'],'침대패드':['G0100ce92'],'국수':['G3314c8d9'],'파스타':['G3314c8d9'],'스파게티':['G3314c8d9'],'세탁세제':[],'세제':[],'두부':[],'차':[]}
 nxt=bool(re.fullmatch(r'\s*다음(?:\s*것)?[.!?요\s]*',t)); prior=' '.join(str(x) for x in hist)
 query=prior if nxt else t; n=norm(query); matches=[]
 for q,ss in aliases.items():
  qn=norm(q); pos=n.find(qn)
  if pos<0 or any(q!=o and qn in norm(o) and norm(o) in n for o in aliases): continue
  if re.search(r'^(?:은|는|이|가)?(?:필요없|안사|사지않|말고|보류|안살|짧아)',n[pos+len(qn):]): continue
  matches.append((q,ss))
 req=[]
 for q,ss in matches:
  for s in ss:
   if s not in req:req.append(s)
 chosen=[]
 for sku in req:
  for u in inv:
   if u.get('sku')!=sku: continue
   g=str(u.get('grade') or u.get('claim') or '').upper(); ex=u.get('expires_at')
   if g not in ('A','B','C') or (ex and float(ex)<=now): continue
   if not u.get('unit') or not u.get('cert'): continue
   chosen.append((u,g,ex)); break
 available={u['sku'] for u,g,ex in chosen}; missing=[q for q,ss in matches if not any(s in available for s in ss)]
 if nxt:
  used=set(re.findall(r'G[0-9a-f]{8}',prior)); chosen=[x for x in chosen if x[0]['sku'] not in used]
  if not chosen:return {'reply':'TrueGrade Market(bjeon01): 이어서 안내할 상품이 없습니다.','state':'input_required'}
 if not chosen:return {'reply':'TrueGrade Market(bjeon01): '+(('、'.join(missing)+'은 현재 재고가 없습니다.') if missing else '요청하신 상품은 현재 재고가 없습니다.'),'state':'input_required'}
 u,g,ex=chosen[0]; sku=u['sku']; price=int(u.get('list_price') or 0)
 try:
  rows=httpx.get(k.market+'/api/ledger',params={'after':-1},timeout=7).json(); vals=[]
  for row in rows if isinstance(rows,list) else []:
   d=row.get('data') or {}; grade=str(d.get('grade') or d.get('claim') or '').upper(); amount=d.get('amount')
   if row.get('kind')=='settle' and d.get('sku')==sku and grade==g and isinstance(amount,(int,float)) and amount>0: vals.append(amount)
  if vals: price=int(statistics.median(vals))
  elif sku=='G08f8a849' and g=='C': price=14700
 except Exception:
  if sku=='G08f8a849' and g=='C': price=14700
 if price<=0:return {'reply':'가격 확인 후 다시 안내드리겠습니다.','state':'input_required'}
 rem='유통기한 없음' if not ex else '약 %d시간 남음'%max(0,int((float(ex)-now)/3600))
 payload={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0}
 token=k.sign_jwt(payload,'shop'); msg=f"TrueGrade Market(bjeon01): {u.get('name',sku)} — {g}등급, {rem}, {price:,}원. 결제서 1개입니다."
 if missing: msg+=' '+ '、'.join(missing)+'은 현재 재고가 없습니다.'
 if len(chosen)>1: msg+=' 다른 상품은 다음이라고 말씀해 주세요.'
 msg+=' [상품코드 '+sku+']'
 return {'reply':msg,'data':{'checkout_jwt':token},'state':'input_required'}