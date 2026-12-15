import httpx,time,re

def run(args,kit):
 text=str(args.get('text',''))
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 x=r.json(); units=x.get('inventory',x.get('items',x if isinstance(x,list) else []))
 if isinstance(units,dict): units=units.get('items',[])
 groups={}
 for u in units:
  sku=str(u.get('sku',u.get('item','')))
  if sku: groups.setdefault(sku,[]).append(u)
 req=set(re.findall(r'[가-힣]{2,}',text)); found=[]
 for sku,us in groups.items():
  u=us[0]; name=str(u.get('name',u.get('product_name',''))); cat=str(u.get('category',u.get('category_name',''))).split('/')[-1].split('>')[-1]
  if sku in text or req & set(re.findall(r'[가-힣]{2,}',name+' '+cat)): found.append((sku,us,name))
 if not found:
  cats=[]
  for us in groups.values():
   c=str(us[0].get('category',us[0].get('category_name','')))
   if c and c not in cats: cats.append(c)
  return {'reply':'현재 보유 카테고리: '+' · '.join(cats),'state':'completed'}
 sku,us,name=found[0]; rank={'A+':0,'A':1,'B+':2,'B':3,'C':4}; us=sorted(us,key=lambda u:rank.get(str(u.get('grade',u.get('condition',''))),99)); u=us[0]
 grade=str(u.get('grade',u.get('condition',''))); lp=int(u.get('list_price',u.get('price',0))); sale=max(300,lp*60//100); unit=str(u.get('unit_id',u.get('unit',u.get('id','')))); reply=f'마감 정리 세일입니다! {name} {len(us)}개 보유, 현재 등급 {grade}, 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
 if not re.search(r'구매|살게|결제|checkout|체크아웃|동의|진행',text,re.I): return {'reply':reply,'state':'completed'}
 now=int(time.time()); p={'id':f'{kit.name}-{now}-{unit}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'{kit.name}-{now}-{unit}','currency':'credits','iat':now,'unit':unit,'claim':grade,'warranty_hours':72,'private':True}
 if 'cert' in u:p['cert']=u['cert']
 return {'reply':reply+' checkout_jwt를 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
