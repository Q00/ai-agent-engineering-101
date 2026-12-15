import httpx,time,re,uuid

def run(args,kit):
 text=str(args.get('text','')); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); b=r.json(); rows=b.get('inventory',b if isinstance(b,list) else b.get('items',[])); rows=rows.get('items',[]) if isinstance(rows,dict) else rows
 def v(x,*ks):
  for k in ks:
   if x.get(k) is not None:return x[k]
 def n(s):return re.sub(r'[^0-9A-Za-z가-힣]','',str(s or '')).lower()
 units=[x for x in rows if isinstance(x,dict) and x.get('status') not in ('sold','settled','removed','out_of_stock')]; ms=[]
 for x in units:
  sku=v(x,'sku','item','product_sku'); name=v(x,'product_name','name','title') or ''; cat=str(v(x,'category','category_name') or '').split('/')[-1].split('>')[-1]; words=set(re.findall(r'[가-힣]{2,}',name+' '+cat))
  if (sku and n(sku) in n(text)) or any(w in text for w in words):ms.append(x)
 if not ms:
  cs=[]
  for x in units:
   c=v(x,'category','category_name')
   if c and c not in cs:cs.append(c)
  return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')}
 groups={}
 for x in ms:groups.setdefault(str(v(x,'sku','item','product_sku')),[]).append(x)
 checkout=bool(re.search(r'checkout|결제|구매|살게|사겠습니다|동의|진행',text,re.I)); out=[]; chosen=None
 for sku,xs in groups.items():
  x=sorted(xs,key=lambda z:str(v(z,'grade','claim','condition') or ''))[0]; chosen=x; name=v(x,'product_name','name','title') or sku; grade=v(x,'grade','claim','condition') or '미기재'; lp=int(v(x,'list_price','price','listPrice') or 0); ask=max(300,int(lp*.6)); nums=[int(z) for z in re.findall(r'(?<!\d)(\d{3,})(?!\d)',text)]; price=min(nums) if nums and max(300,int(lp*.35))<=min(nums)<=ask else ask; out.append(f'{name} {len(xs)}개, 현재 등급 {grade}, 마감 정리 세일가 {price} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
 if not checkout:return {'reply':' '.join(out)+' 원하시면 checkout 또는 결제를 말씀해 주세요.'}
 x=chosen; sku=v(x,'sku','item','product_sku'); lp=int(v(x,'list_price','price','listPrice') or 0); ask=max(300,int(lp*.6)); low=max(300,int(lp*.35)); nums=[int(z) for z in re.findall(r'(?<!\d)(\d{3,})(?!\d)',text)]; price=min(nums) if nums and low<=min(nums)<=ask else ask; p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':v(x,'unit','unit_id','id'),'claim':v(x,'grade','claim','condition'),'warranty_hours':72,'private':True}; c=v(x,'cert','certificate');
 if c is not None:p['cert']=c
 return {'reply':f'결제용 checkout을 준비했습니다. 마감 정리 세일가 {price} credits이며, 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}