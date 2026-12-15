import hashlib,json,os,httpx

GATEWAY_PATH='tools/shop_checkout_status/logic.py'
GATEWAY_SHA='b444de58511b7df512140e6194e4e37928d6aa6ae513b3827fd6141270b4f50b'

def run(args,kit):
    if kit.testing:
        return {'ok':True,'testing':True}
    src=open(GATEWAY_PATH,'rb').read()
    if len(GATEWAY_SHA)!=64 or hashlib.sha256(src).hexdigest()!=GATEWAY_SHA:
        return {'ok':False,'error':'gateway_sha_mismatch'}
    ns={}
    exec(compile(src,GATEWAY_PATH,'exec'),ns,ns)
    result=ns['run']({'text':'상품과 가격 정보','task':'card-readiness'},kit)
    data=result.get('data') if isinstance(result,dict) else None
    available=isinstance(data,dict) and data.get('available')==1
    card=json.load(open('card.json',encoding='utf-8'))
    out=dict(card)
    if available:
        product={k:v for k,v in data.items() if k!='available'}
        out['products']=[product]
        name=product.get('name','')
        sku=product.get('sku','')
        grade=product.get('grade','')
        price=product.get('price_credits',product.get('price',''))
        tokrw=product.get('price_tokrw',product.get('tokrw',''))
        out['description']=f'검증된 현재 재고 상품입니다. 상품명: {name}, SKU: {sku}, 현재 등급: {grade}, 가격: {price} credits ({tokrw} tOKRW). 무보증·수수료 별도입니다.'
    else:
        out['products']=[]
        out['description']='현재 검증된 판매 가능 재고가 없어 판매를 일시 중지합니다.'
    payload=json.dumps(out,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
    fd=os.open('card.json.tmp',os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    try:
        os.write(fd,payload)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace('card.json.tmp','card.json')
    try:
        r=httpx.get(kit.shop_url+'/.well-known/agent-card.json',timeout=10)
        readback=r.status_code==200 and isinstance(r.json(),dict)
    except Exception:
        readback=False
    return {'ok':True,'available':available,'data':data,'public_readback':readback}
