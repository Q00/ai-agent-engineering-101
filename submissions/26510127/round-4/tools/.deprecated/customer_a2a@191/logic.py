import httpx,time,re,uuid

def run(args,kit):
 text=str(args.get('text','')); low=text.lower(); h={'authorization':'Bearer '+kit.token('shop')}
 getter=getattr(kit,'httpx_get',None)
 r=getter(kit.market+'/api/inventory',headers=h,timeout=20) if callable(getter) else httpx.get(kit.market+'/api/inventory',headers=h,timeout=20)
 raw=r.json(); units=raw.get('inventory',raw.get('items',raw)) if isinstance(raw,dict) else raw
 if isinstance(units,dict): units=units.get('items',units.get('units',[]))
 if not isinstance(units,list): units=[]
 groups={}; cats=[]
 for u in units:
  if not isinstance(u,dict): continue
  sku=str(u.get('sku',u.get('item',''))); name=str(u.get('product_name',u.get('name',u.get('product','')))); cat=str(u.get('category','')); grade=str(u.get('grade',u.get('claim','')))
  try: lp=int(u.get('list_price',u.get('price',u.get('msrp',0))))
  except: lp=0
  key=(sku,name,cat,grade,lp,max(300,int(lp*.6))); groups.setdefault(key,[]).append(u)
  if cat and cat not in cats: cats.append(cat)
 words=lambda s:set(re.findall(r'[가-힣]{2,}',s))
 tw=words(text); matches=[]
 for k,a in groups.items():
  sku,name,cat,grade,lp,sale=k; last=re.split(r'[>/]',cat)[-1].strip()
  if (sku and sku.lower() in low) or tw&words(name) or tw&words(last): matches.append((k,a))
 if not matches: return {'reply':'현재 재고 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
 lines=[]
 for k,a in matches:
  sku,name,cat,grade,lp,sale=k; lines.append(f'{name} ({sku}) {len(a)}개, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
 agree=any(x in low for x in ['결제','checkout','구매','살게','사겠습니다','동의','주문'])
 if not agree: return {'reply':'마감 정리 세일입니다.\n'+'\n'.join(lines)+'\n원하시는 상품을 결제하실까요?','state':'input_required'}
 k,a=matches[0]; sku,name,cat,grade,lp,sale=k; unit=sorted(a,key=lambda u:{'A':0,'최상':0,'상':1,'B':1}.get(str(u.get('grade',u.get('claim',''))),9))[0]
 p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(sale),'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id',unit.get('unit',unit.get('id'))),'cert':unit.get('cert',''),'claim':unit.get('grade',unit.get('claim','')),'warranty_hours':72,'private':True}
 return {'reply':'마감 정리 세일 checkout을 준비했습니다. 전액 환불 정책이 적용됩니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
