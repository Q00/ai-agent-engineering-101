import re,time,httpx

def run(args,kit):
 t=str(args.get('text',''))
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); d=r.json()
 xs=d.get('inventory',d.get('items',d.get('stock',d if isinstance(d,list) else [])))
 if isinstance(xs,dict): xs=list(xs.values())
 def val(x,*ks,default=''):
  for k in ks:
   if isinstance(x,dict) and k in x and x[k] is not None:return x[k]
  return default
 def textvals(x):
  if isinstance(x,dict):
   z=[]
   for k,v in x.items():
    if k not in ('cert','certificate'): z += textvals(v)
   return z
  if isinstance(x,list): return sum((textvals(v) for v in x),[])
  return [str(x)]
 def toks(s): return set(re.findall(r'[가-힣]{2,}',str(s)))
 hits=[]
 for x in xs:
  sku=str(val(x,'sku','item','product_sku'))
  name=str(val(x,'name','product_name','title','product'))
  cat=str(val(x,'category','category_name','category_path'))
  if sku and sku in t or toks(t)&(toks(name)|toks(cat)|set(sum((list(toks(v)) for v in textvals(x)),[]))): hits.append(x)
 if not hits:
  cats=[]
  for x in xs:
   c=str(val(x,'category','category_name','category_path'))
   if c and c not in cats: cats.append(c)
  return {'reply':'현재 보유 카테고리: '+', '.join(cats)}
 sku=str(val(hits[0],'sku','item','product_sku')); same=[x for x in hits if str(val(x,'sku','item','product_sku'))==sku]
 same.sort(key=lambda x:{'A+':0,'A':1,'B':2,'C':3}.get(str(val(x,'grade','condition','claim')),9))
 x=same[0]; name=str(val(x,'name','product_name','title',default=sku)); grade=str(val(x,'grade','condition','claim',default='미상')); lp=int(val(x,'list_price','price','msrp',default=0)); price=max(300,int(lp*.6)); reply=f'마감 정리 세일입니다! {name} {len(same)}개 보유, 현재 등급 {grade}, 마감가 {price} credits (정가 {lp} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
 agree=any(q in t.lower() for q in ['checkout','결제','살게','구매','사겠습니다','주세요','동의'])
 out={'reply':reply+(' 결제 진행하겠습니다.' if agree else '')}
 if agree:
  now=int(time.time()); unit=val(x,'unit','unit_id','unitId','id'); cert=val(x,'cert','certificate',default=None); p={'id':f'{kit.name}-{now}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':f'{kit.name}-{now}-sale','currency':'credits','iat':now,'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}; out['data']={'checkout_jwt':kit.sign_jwt(p,'shop')}
 return out