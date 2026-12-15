import time,re,uuid,httpx

def run(args,kit):
 text=str(args.get('text','')); raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json(); units=raw if isinstance(raw,list) else next((raw[k] for k in ('inventory','items','units','stock','products') if isinstance(raw.get(k),list)),[])
 def g(u,*ks): return next((u[k] for k in ks if isinstance(u,dict) and u.get(k) is not None),'')
 def sku(u): return str(g(u,'sku','item','product_sku','item_sku'))
 def nm(u): return str(g(u,'name','product_name','product','title'))
 def ca(u): return str(g(u,'category','category_name','categoryPath'))
 def gr(u): return str(g(u,'grade','current_grade','condition') or '미상')
 def lp(u): return int(g(u,'list_price','price','msrp','listPrice') or 0)
 found=[u for u in units if any(t and t in text for t in [sku(u)]+re.findall(r'[가-힣]{2,}',nm(u)+' '+ca(u).split('/')[-1]))]
 if not found:
  cs=[]
  for u in units:
   c=ca(u)
   if c and c not in cs: cs.append(c)
  return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')}
 groups={}
 for u in found: groups.setdefault(sku(u),[]).append(u)
 lines=[]
 for s,us in groups.items():
  us.sort(key=lambda u:{'A':0,'B':1,'C':2}.get(gr(u),3)); p=lp(us[0]); lines.append(f'{nm(us[0])} {len(us)}개, 현재 등급 {gr(us[0])}, 마감 정리 세일 가격 {max(300,p*60//100)} credits(정가 {p} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.')
 if not re.search(r'결제|checkout|체크아웃|주문|구매|살게|사고 싶|동의|진행',text,re.I): return {'reply':' '.join(lines)}
 s,us=next(iter(groups.items())); us.sort(key=lambda u:{'A':0,'B':1,'C':2}.get(gr(u),3)); u=us[0]; p=lp(u); payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':s,'price':max(300,p*60//100),'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':g(u,'unit','unit_id','id'),'cert':g(u,'cert'),'claim':gr(u),'warranty_hours':72,'private':True}; return {'reply':f'결제 가능합니다. 마감 정리 세일 가격 {payload["price"]} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}