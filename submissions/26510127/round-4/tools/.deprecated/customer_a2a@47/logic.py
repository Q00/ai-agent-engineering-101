import httpx,time,re,uuid

def run(args,kit):
 t=str(args.get('text','')); h={'authorization':'Bearer '+kit.token('shop')}; r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); r.raise_for_status(); x=r.json(); us=x.get('inventory',x.get('items',x if isinstance(x,list) else [])); us=us.get('items',[]) if isinstance(us,dict) else us
 def v(u,*ks):
  for k in ks:
   if isinstance(u,dict) and k in u:return u[k]
  return None
 def ws(s):return set(re.findall(r'[가-힣]{2,}',str(s or '')))
 gs={}
 for u in us:
  q=v(u,'sku','item','product_sku')
  if q is not None:gs.setdefault(str(q),[]).append(u)
 ms=[]
 for q,a in gs.items():
  u=a[0]; n=v(u,'product_name','name','product') or q; c=str(v(u,'category','category_name') or '').split('>')[-1].split('/')[-1]
  if q in t or (ws(n)|ws(c)) & ws(t):ms.append((q,a,n))
 if not ms:
  cs=[]
  for a in gs.values():
   c=v(a[0],'category','category_name')
   if c and c not in cs:cs.append(str(c))
  return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')+'입니다.','state':'completed'}
 q,a,n=ms[0]
 def g(u):return str(v(u,'grade','current_grade','condition') or 'unknown')
 rk={'A+':0,'A':1,'B':2,'C':3};a=sorted(a,key=lambda u:rk.get(g(u),9));u=a[0]; lp=int(v(u,'list_price','price','msrp','sale_price') or 0);p=max(300,lp*60//100);gr=g(u);reply=f'{n} ({q}) {len(a)}개 보유, 현재 등급 {gr}, 마감 정리 세일 가격 {p} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 전액 환불합니다.'
 if not re.search(r'구매|결제|checkout|살게|사겠습니다|동의|주문',t,re.I):return {'reply':reply,'state':'completed'}
 cert=v(u,'cert','certificate');z={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':q,'price':p,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':v(u,'unit','unit_id','id'),'claim':gr,'warranty_hours':72,'private':True}
 if cert is not None:z['cert']=cert
 return {'reply':reply+' 결제용 checkout_jwt를 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(z,'shop')},'state':'completed'}