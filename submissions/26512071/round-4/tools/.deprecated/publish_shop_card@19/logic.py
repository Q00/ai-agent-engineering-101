import hashlib,json,os,httpx
GATEWAY_PATH='tools/shop_checkout_status/logic.py'
GATEWAY_SHA='8ca32b7b1468421adb360e8e2faf291250fe98e9c338de92c66058a4c89b7c45'
def _get(kit,path):
 r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 if r.status_code!=200: raise RuntimeError('http_'+str(r.status_code))
 return r.json()
def run(args,kit):
 if kit.testing:return {'ok':True,'testing':True}
 src=open(GATEWAY_PATH,'rb').read(); sha=hashlib.sha256(src).hexdigest()
 if sha!=GATEWAY_SHA:return {'ok':False,'error':'gateway_sha_mismatch','gateway_sha':sha}
 inv=_get(kit,'/api/inventory'); units=inv.get('units',inv.get('inventory',[])) if isinstance(inv,dict) else inv
 skus=[]
 for u in units if isinstance(units,list) else []:
  if isinstance(u,dict) and u.get('sku') and u['sku'] not in skus: skus.append(u['sku'])
 ns={}; exec(compile(src,GATEWAY_PATH,'exec'),ns,ns); products=[]
 for sku in skus:
  r=ns['run']({'text':'가격정보만 비구매','data':{'sku':sku},'task_id':'card-readiness-'+sku},kit); d=r.get('data') if isinstance(r,dict) else None
  if isinstance(d,dict) and (d.get('stock',0)>0 or d.get('available')==1): products.append(d)
 card=json.load(open('card.json',encoding='utf-8')); out=dict(card); out['products']=products
 out['description']='검증된 현재 재고 상품입니다. 가격·등급·유통기한·수수료를 별도 표시하며 무보증입니다.' if products else '현재 검증된 판매 가능 재고가 없어 판매를 일시 중지합니다.'
 payload=json.dumps(out,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8'); fd=os.open('card.json.tmp',os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
 try: os.write(fd,payload); os.fsync(fd)
 finally: os.close(fd)
 os.replace('card.json.tmp','card.json')
 try:
  r=httpx.get(kit.shop_url+'/.well-known/agent-card.json',timeout=10); rb=r.status_code==200 and r.json().get('products')==products
 except Exception: rb=False
 return {'ok':True,'products':products,'gateway_sha':sha,'public_readback':rb}
