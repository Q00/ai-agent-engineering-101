import httpx,re,time,uuid

def run(args,kit):
 text=str(args.get('text','')); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); raw=r.json(); rows=raw.get('inventory',raw) if isinstance(raw,dict) else raw; rows=list(rows.values()) if isinstance(rows,dict) else rows
 def g(x,*ks,d=None):
  for k in ks:
   if isinstance(x,dict) and x.get(k) is not None:return x[k]
  return d
 def ws(s):return set(re.findall(r'[A-Za-z0-9_-]+|[가-힣]{2,}',str(s or '')))
 ms=[]
 for x in rows or []:
  q=int(g(x,'quantity','qty','count',d=0) or 0); us=g(x,'units','stock',d=[]); us=list(us.values()) if isinstance(us,dict) else us
  q=max(q,len(us))
  sku=str(g(x,'sku','item','id',d='')); name=str(g(x,'product_name','name','product',d=sku)); cat=str(g(x,'category','category_name',d='')); last=cat.replace('/','>').split('>')[-1].strip()
  if q>0 and any(w in text for w in ws(sku)|ws(name)|ws(last)):ms.append((x,us,q))
 if not ms:
  return {'reply':'현재 보유 카테고리: '+', '.join(dict.fromkeys(str(g(x,'category','category_name',d='')) for x in rows if int(g(x,'quantity','qty','count',d=0) or 0)>0))}
 x,us,q=ms[0]; sku=str(g(x,'sku','item','id',d='')); name=str(g(x,'product_name','name','product',d=sku)); grade=str(g(x,'grade','current_grade','condition',d='')); lp=int(g(x,'list_price','price','original_price',d=0) or 0); sale=max(300,lp*60//100); valid=[u for u in us if isinstance(u,dict)]; u=sorted(valid,key=lambda z:{'A+':0,'A':0,'새상품':0,'B':1,'C':2}.get(str(g(z,'grade','current_grade',d=grade)),1))[0] if valid else x; uid=g(u,'unit_id','unit','id',d=''); cert=g(u,'cert',d=None); agree=bool(re.search(r'구매|살게|결제|체크아웃|checkout|동의|진행',text,re.I)); msg=f'마감 정리 세일입니다! {name} {q}개 보유, 현재 등급 {grade}, 세일가 {sale} credits (정가 {lp} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
 if not agree:return {'reply':msg+' 구매·결제를 원하시면 말씀해 주세요.'}
 p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'claim':grade,'warranty_hours':72,'private':True};
 if cert is not None:p['cert']=cert
 return {'reply':msg+' 결제를 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}