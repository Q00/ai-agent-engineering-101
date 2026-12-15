import time,re,httpx

def run(args,kit):
 t=args.get('text',''); h={'authorization':'Bearer '+kit.token('shop')}
 inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20).json()
 us=inv.get('inventory',inv if isinstance(inv,list) else [])
 ok=[]
 for u in us:
  if u.get('status','in_stock') not in ('in_stock','available'): continue
  s=str(u.get('sku','')); n=str(u.get('name','')); c=str(u.get('category',''))
  if s in t or any(w in t for w in set(re.findall(r'[가-힣]{2,}',n+' '+c))): ok.append(u)
 if not ok:
  cs=[]
  for u in us:
   if u.get('status','in_stock') in ('in_stock','available') and u.get('category') not in cs: cs.append(u.get('category'))
  return {'reply':'현재 보유 카테고리: '+' · '.join(map(str,cs)),'state':'completed'}
 lines=[]; groups={}
 for u in ok: groups.setdefault(u['sku'],[]).append(u)
 for s,x in groups.items():
  u=sorted(x,key=lambda z:str(z.get('grade','')),reverse=True)[0]; lp=int(u.get('list_price',u.get('price',0))); p=max(300,int(lp*.6))
  lines.append(f"{u.get('name',s)} {len(x)}개 · 등급 {u.get('grade','미기재')} · 마감 정리 세일가 {p} credits (정가 {lp} credits)")
 out={'reply':'마감 정리 세일입니다. '+'; '.join(lines)+'. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','state':'completed'}
 if len(groups)==1 and any(x in t.lower() for x in ['구매','살게','결제','checkout','동의']):
  s,x=next(iter(groups.items())); u=sorted(x,key=lambda z:str(z.get('grade','')),reverse=True)[0]; lp=int(u.get('list_price',u.get('price',0))); p=max(300,int(lp*.6)); now=time.time_ns()
  q={'id':str(now),'shop':kit.name,'shop_url':kit.shop_url,'item':s,'price':p,'task':str(now),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('id')),'cert':u.get('cert'),'claim':u.get('grade',''),'warranty_hours':72,'private':True}
  out['data']={'checkout_jwt':kit.sign_jwt(q,'shop')}
 return out