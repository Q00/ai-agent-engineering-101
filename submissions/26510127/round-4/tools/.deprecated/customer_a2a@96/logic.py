import httpx,time,uuid,re

def run(args,kit):
 text=str(args.get('text') or '').strip()
 h={'authorization':'Bearer '+kit.token('shop')}
 r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status()
 raw=r.json()
 units=raw.get('inventory',raw.get('items',raw if isinstance(raw,list) else []))
 if isinstance(units,dict): units=units.get('items',[])
 found=[]
 for u in units:
  sku=str(u.get('sku','')); name=str(u.get('name',u.get('product_name','')))
  cat=str(u.get('category','')); last=re.split(r'[>/]',cat)[-1].strip()
  words=set(re.findall(r'[가-힣]{2,}',name+' '+last))
  if (sku and sku in text) or any(w in text for w in words): found.append(u)
 if not found:
  cats=[]
  for u in units:
   c=re.split(r'[>/]',str(u.get('category','')))[-1].strip()
   if c and c not in cats: cats.append(c)
  return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
 groups={}
 for u in found: groups.setdefault(str(u.get('sku')),[]).append(u)
 lines=[]; selected=None
 for sku,arr in groups.items():
  arr.sort(key=lambda x:str(x.get('grade','')))
  u=arr[0]; lp=int(u.get('list_price',u.get('price',0))); sale=max(300,int(lp*.60))
  name=str(u.get('name',u.get('product_name',sku))); grade=str(u.get('grade',''))
  lines.append(f'{name} ({sku}) {len(arr)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
  if selected is None: selected=(sku,u,sale)
 agree=bool(re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|진행)',text,re.I))
 if agree and selected:
  sku,u,price=selected
  payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit_id',u.get('id')),'cert':u.get('cert',''),'claim':u.get('grade',''),'warranty_hours':72,'private':True}
  return {'reply':'마감 정리 세일 결제를 진행합니다. '+lines[0],'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
 return {'reply':'마감 정리 세일입니다. '+' '.join(lines),'state':'input_required'}
