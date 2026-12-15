import httpx,time,re,uuid
def run(args,kit):
 text=str(args.get('text','')); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); inv=r.json(); us=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else [])); p={}
 for u in us:
  if isinstance(u,dict) and (u.get('sku') or u.get('item')): p.setdefault(u.get('sku') or u.get('item'),[]).append(u)
 def g(u,*ks):
  for k in ks:
   if u.get(k) is not None:return u[k]
 def ws(s):return set(re.findall(r'[가-힣]{2,}',str(s or '')))
 hit=[]
 for sku,a in p.items():
  u=a[0]; n=g(u,'product_name','name','product','title') or sku;c=str(g(u,'category','category_name') or '').split('/')[-1].split('>')[-1].strip()
  if str(sku).lower() in text.lower() or (ws(n)|ws(c))&ws(text):hit.append((sku,a,n))
 if not hit:return {'reply':'현재 보유 카테고리: '+', '.join(str(g(a[0],'category','category_name') or '기타') for a in p.values())}
 sku,a,n=hit[0]; a=sorted(a,key=lambda u:str(g(u,'grade','condition','quality') or '') not in ('새상품','A','A+','new'));u=a[0]; grade=g(u,'grade','condition','quality') or '미기재';lp=int(g(u,'list_price','price','msrp','base_price') or 0);price=max(300,int(lp*.6));reply=f'✨ 마감 정리 세일! {n} {len(a)}개, 현재 등급 {grade}, 마감 세일가 {price} credits (정가 {lp} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
 if not re.search(r'checkout|결제|구매|살게|사겠|동의|진행',text,re.I):return {'reply':reply}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':g(u,'unit','unit_id','id'),'cert':g(u,'cert'),'claim':grade,'warranty_hours':72,'private':True}
 return {'reply':reply+' 결제용 서명을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}