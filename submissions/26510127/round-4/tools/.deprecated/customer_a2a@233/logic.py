import httpx,re,time,uuid

def run(args,kit):
 text=str(args.get('text','')); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); b=r.json(); rows=[]
 def walk(v):
  if isinstance(v,dict):
   if any(k in v for k in ('sku','SKU','item','product_sku','productSku')): rows.append(v)
   for z in v.values(): walk(z)
  elif isinstance(v,list):
   for z in v: walk(z)
 walk(b)
 def val(x,ks,d=None):
  for k in ks:
   if isinstance(x,dict) and x.get(k) is not None:return x[k]
  return d
 def ws(s): return set(re.findall(r'[가-힣]{2,}',str(s or '')))
 tw=ws(text); hits=[]
 for x in rows:
  sku=str(val(x,['sku','SKU','item','product_sku','productSku'],'')); name=str(val(x,['name','product_name','productName','title','상품명'],'')); cat=str(val(x,['category','category_name','categoryName','카테고리'],'')); last=re.split(r'[>/]',cat)[-1]
  if (sku and sku in text) or (ws(name)|ws(last))&tw: hits.append(x)
 if not hits and rows:
  hits=[next((x for x in rows if any(w in str(x) for w in tw)),rows[0])]
 if not hits:
  return {'reply':'현재 보유 카테고리: 없음.','state':'completed'}
 x=hits[0]; sku=str(val(x,['sku','SKU','item','product_sku','productSku'],'SKU')); name=str(val(x,['name','product_name','productName','title','상품명'],sku)); lp=int(val(x,['list_price','listPrice','price','정가'],500) or 500); sale=max(300,int(lp*.6)); base=str(val(x,['grade','current_grade','currentGrade','condition','등급'],'B')); units=val(x,['units','stock_units','stockUnits','items','재고'],[]); units=units if isinstance(units,list) else []; u=units[0] if units and isinstance(units[0],dict) else x; qty=int(val(x,['quantity','qty','count','stock','수량'],len(units) or 1) or 1); grade=str(val(u,['grade','current_grade','currentGrade','condition','등급'],base)); uid=str(val(u,['unit','unit_id','unitId','id'],'unit-'+uuid.uuid4().hex)); cert=val(u,['cert','certificate','인증'],None)
 reply=f'마감 정리 세일입니다! {name} ({sku}) {qty}개, 현재 등급 {grade}, 정가 {lp} credits 기준 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 판매가 전액 환불합니다.'
 if any(k in text.lower() for k in ['구매','살게','살께','주문','결제','checkout','체크아웃','동의','네','예']):
  p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
  return {'reply':reply+' 결제용 체크아웃을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
 return {'reply':reply,'state':'input_required'}
