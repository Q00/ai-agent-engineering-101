import httpx,time,uuid,re

def run(args,kit):
 t=str(args.get('text') or '')
 h={'authorization':'Bearer '+kit.token('shop')}
 r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20);r.raise_for_status(); raw=r.json()
 us=raw.get('inventory',raw.get('items',raw if isinstance(raw,list) else [])); us=us.get('items',[]) if isinstance(us,dict) else us
 def last(c): return re.split(r'[>/]',str(c))[-1].strip()
 found=[]
 for u in us:
  sku=str(u.get('sku','')); name=str(u.get('name',u.get('product_name',''))); words=set(re.findall(r'[가-힣]{2,}',name+' '+last(u.get('category',''))))
  if (sku and sku in t) or any(w in t for w in words): found.append(u)
 if not found:
  cs=[]
  for u in us:
   c=last(u.get('category',''))
   if c and c not in cs: cs.append(c)
  return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음'),'state':'completed'}
 gs={}
 for u in found: gs.setdefault(str(u.get('sku')),[]).append(u)
 lines=[]; sel=None
 for sku,a in gs.items():
  rank={'A':0,'B':1,'C':2,'D':3}; a.sort(key=lambda x:rank.get(str(x.get('grade','')),9)); u=a[0]
  lp=int(u.get('list_price',u.get('price',0))); p=max(300,int(lp*.60)); n=str(u.get('name',u.get('product_name',sku))); g=str(u.get('grade',''))
  lines.append(f'{n} ({sku}) {len(a)}개, 현재 등급 {g}, 마감 정리 세일가 {p} credits. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
  if sel is None: sel=(sku,u,p)
 if re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|진행)',t,re.I):
  sku,u,p=sel; payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('unit_id',u.get('id'))),'cert':u.get('cert',''),'claim':u.get('grade',''),'warranty_hours':72,'private':True}
  return {'reply':'마감 정리 세일 결제를 진행합니다. '+lines[0],'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
 return {'reply':'마감 정리 세일입니다. '+' '.join(lines),'state':'input_required'}
