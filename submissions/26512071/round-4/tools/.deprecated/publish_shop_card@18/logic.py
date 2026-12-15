import hashlib,json,os,httpx
GATEWAY_PATH='tools/shop_checkout_status/logic.py'
GATEWAY_SHA='08ef3ea29c9376f2d8ae919ec6a8e760c6e8d7ac72e498491dce7d56fe6acfcf'
def _get(kit,path):
    r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
    if r.status_code!=200: raise RuntimeError('http_'+str(r.status_code))
    return r.json()
def run(args,kit):
    if kit.testing:return {'ok':True,'testing':True}
    src=open(GATEWAY_PATH,'rb').read(); gateway_sha=hashlib.sha256(src).hexdigest()
    if gateway_sha!=GATEWAY_SHA:return {'ok':False,'error':'gateway_sha_mismatch','gateway_sha':gateway_sha}
    inv=_get(kit,'/api/inventory')
    units=inv.get('units',inv.get('inventory',[])) if isinstance(inv,dict) else inv
    sku=units[0].get('sku') if units else None
    ns={}; exec(compile(src,GATEWAY_PATH,'exec'),ns,ns)
    result=ns['run']({'text':'상품과 가격 정보','data':({'sku':sku} if sku else {}),'task':'card-readiness'},kit)
    data=result.get('data') if isinstance(result,dict) else None
    available=isinstance(data,dict) and data.get('available')==1
    card=json.load(open('card.json',encoding='utf-8')); out=dict(card)
    if available:
        product={k:v for k,v in data.items() if k!='available'}; out['products']=[product]
        out['description']=f"검증된 현재 재고 상품입니다. 상품명: {product.get('name','')}, SKU: {product.get('sku','')}, 현재 등급: {product.get('grade','')}, 가격: {product.get('price_credits',product.get('price',''))} credits ({product.get('price_tokrw',product.get('tokrw',''))} tOKRW). 무보증·수수료 별도입니다."
    else:
        out['products']=[]; out['description']='현재 검증된 판매 가능 재고가 없어 판매를 일시 중지합니다.'
    payload=json.dumps(out,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
    fd=os.open('card.json.tmp',os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    try: os.write(fd,payload); os.fsync(fd)
    finally: os.close(fd)
    os.replace('card.json.tmp','card.json')
    try:
        r=httpx.get(kit.shop_url+'/.well-known/agent-card.json',timeout=10)
        readback=r.status_code==200 and isinstance(r.json(),dict) and r.json().get('products')==out.get('products')
    except Exception: readback=False
    return {'ok':True,'available':available,'data':data,'gateway_sha':gateway_sha,'public_readback':readback}
