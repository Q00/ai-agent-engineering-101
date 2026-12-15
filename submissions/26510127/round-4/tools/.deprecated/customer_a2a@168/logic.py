import json,time,re,uuid,httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); x=r.json(); us=x.get('inventory',x if isinstance(x,list) else x.get('items',[])); t=str(args.get('text','')); ms=[]
 for u in us:
  sku=str(u.get('sku','')); name=str(u.get('name',u.get('product_name',''))); cat=str(u.get('category','')).split('/')[-1].split('>')[-1]; words=set(re.findall(r'[가-힣]{2,}',name+' '+cat))
  if (sku and sku.lower() in t.lower()) or any(w in t for w in words): ms.append(u)
 if not ms:
  cs=[]
  for u in us:
   c=str(u.get('category',''))
   if c and c not in cs: cs.append(c)
  return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')}
 sku=str(ms[0].get('sku','')); same=[u for u in us if str(u.get('sku',''))==sku]; same.sort(key=lambda u:{'new':0,'A':0,'B':1,'C':2}.get(str(u.get('grade',u.get('claim',''))),9)); u=same[0]; name=str(u.get('name',u.get('product_name',''))); grade=str(u.get('grade',u.get('claim',''))); lp=int(u.get('list_price',u.get('price',0))); sale=max(300,lp*60//100); msg=f'마감 정리 세일입니다! {name} {len(same)}개, 현재 등급 {grade}, 정가 {lp} credits 기준 판매가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 결제 전액을 환불합니다.'
 if not re.search(r'구매|살게|사겠습니다|결제|checkout|체크아웃|동의|진행',t,re.I): return {'reply':msg+' 구매하실까요?'}
 p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':str(u.get('unit',u.get('unit_id',u.get('id','')))),'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}; return {'reply':msg+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
