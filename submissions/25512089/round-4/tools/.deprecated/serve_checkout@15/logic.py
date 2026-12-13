import re,time,httpx

def run(args,kit):
 d=args.get('data') if isinstance(args.get('data'),dict) else {}; text=str(args.get('text',''))
 sku=args.get('sku') or d.get('sku'); product=args.get('product_name') or d.get('product_name'); grade=args.get('grade') or d.get('grade'); qty=args.get('qty') or d.get('qty') or 1
 m=re.search(r'\b([ABC])\s*(?:등급|grade)\b',text,re.I)
 if not grade and m: grade=m.group(1).upper()
 try: qty=int(qty)
 except: return {'state':'rejected','reply':'수량이 올바르지 않습니다.'}
 if qty<1 or qty>50:return {'state':'rejected','reply':'수량은 1~50개입니다.'}
 r=httpx.get(kit.shop_url.rstrip('/')+'/api/inventory',timeout=15)
 if r.status_code!=200:return {'state':'rejected','reply':'재고를 확인할 수 없습니다.'}
 b=r.json(); inv=b.get('inventory',b.get('items',b if isinstance(b,list) else [])); now=time.time(); found=[]
 aliases={'생수':'water','물':'water','쌀':'rice','계란':'eggs','달걀':'eggs','김치':'kimchi','차':'tea','두부':'tofu','채소':'vegetables'}
 for u in inv:
  if not isinstance(u,dict):continue
  e=u.get('expires_at')
  try:
   if e is not None and (float(e)/1000 if float(e)>1e11 else float(e))<=now:continue
  except:pass
  if sku and str(u.get('sku'))!=str(sku):continue
  if grade and str(u.get('grade','')).upper()!=str(grade).upper():continue
  if not sku and product and aliases.get(str(product).lower(),str(product).lower()) not in (str(u.get('product_name',''))+' '+str(u.get('sku',''))).lower():continue
  found.append(u)
 if len(found)<qty:return {'state':'rejected','reply':'판매 가능한 재고가 부족합니다.'}
 found.sort(key=lambda u:(u.get('expires_at') is None,str(u.get('expires_at') or ''))); out=[]
 for u in found[:qty]:
  c=u.get('acquisition_cost',u.get('unit_cost',u.get('cost')))
  if c is None:return {'state':'rejected','reply':'원가가 없어 안전한 가격을 계산할 수 없습니다.'}
  try:c=float(c)
  except:return {'state':'rejected','reply':'원가가 올바르지 않습니다.'}
  try:s=float(u.get('supplied_at',now)); s=s/1000 if s>1e11 else s
  except:s=now
  storage=c*.005*max(0,(now-s)/3600); price=int((c+storage+210)*1.10/.99+0.999)
  p={'sku':u.get('sku'),'product_name':u.get('product_name'),'grade':u.get('grade'),'qty':1,'price':price,'expires_at':u.get('expires_at'),'task_id':args.get('task_id'),'context_id':args.get('context_id')}
  out.append({'sku':u.get('sku'),'price':price,'checkout_jwt':kit.sign_jwt(p,'shop')})
 return {'state':'completed','reply':f'{len(out)}개 체크아웃을 발급했습니다. 발급은 판매 완료가 아닙니다.','data':{'checkouts':out}}