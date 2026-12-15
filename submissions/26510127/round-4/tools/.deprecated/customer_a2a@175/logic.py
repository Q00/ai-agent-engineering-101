import time,re,uuid,httpx
def run(args,kit):
 t=str(args.get('text','')); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); b=r.json(); rows=b.get('inventory',b if isinstance(b,list) else b.get('items',[])); words=set(re.findall(r'[가-힣]{2,}',t))
 def g(x,*ks):
  for k in ks:
   if isinstance(x,dict) and x.get(k) is not None:return x[k]
 def units(x):
  u=g(x,'units','items','stock'); return u if isinstance(u,list) else [{'unit_id':None,'grade':g(x,'grade','current_grade'),'cert':g(x,'cert')} for _ in range(int(g(x,'quantity','qty','count') or 0))]
 def name(x):return str(g(x,'product_name','name','product','title') or '')
 def sku(x):return str(g(x,'sku','item','product_sku') or '')
 def cat(x):return str(g(x,'category','category_name','cat') or '')
 hit=[x for x in rows if sku(x) in t or any(w in name(x)+' '+cat(x).split('/')[-1] for w in words)]
 if not hit:
  return {'reply':'현재 보유 카테고리: '+' / '.join(dict.fromkeys(cat(x) for x in rows if cat(x))),'state':'completed'}
 agree=bool(re.search(r'동의|구매|결제|checkout|체크아웃|살게|주문',t,re.I)); out=[]
 for x in hit:
  u=units(x); lp=int(g(x,'list_price','price','listPrice') or 0); p=max(300,int(lp*.6)); grade=g(x,'grade','current_grade') or (u[0].get('grade') if u else '미상'); line=f'{name(x)} {len(u)}개, 현재 등급 {grade}, 마감 정리 세일가 {p} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'; out.append(line)
  if agree and u and sku(x):
   z=sorted(u,key=lambda q:str(q.get('grade',q.get('current_grade',''))),reverse=True)[0]; payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku(x),'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':g(z,'unit','unit_id','id'),'cert':g(z,'cert'),'claim':g(z,'grade','current_grade') or grade,'warranty_hours':72,'private':True}; return {'reply':line+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
 return {'reply':' '.join(out),'state':'completed'}