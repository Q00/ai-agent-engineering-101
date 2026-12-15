import json, os, httpx
FOOD_SKU='G02f9f99c'
STATE='kimchi_checkout_state_v1.json'
GATEWAY_SHA='8ca32b7b1468421adb360e8e2faf291250fe98e9c338de92c66058a4c89b7c45'
def _get(kit,path):
    r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
    if r.status_code!=200: raise RuntimeError('http_'+str(r.status_code))
    return r.json()
def _food_reserved():
    if not os.path.exists(STATE): return False
    try:
        d=json.load(open(STATE,encoding='utf-8'))
        if not isinstance(d,dict) or d.get('schema')!='kimchi-checkout-v1' or not isinstance(d.get('reservations'),dict): return True
        for v in d['reservations'].values():
            if isinstance(v,dict) and str(v.get('state','')).upper() in {'RESERVED','SIGNED','PAYMENT_PENDING','UNKNOWN'}: return True
        return False
    except Exception: return True
def run(args,kit):
    if kit.testing: return {'ok':True,'testing':True}
    try:
        inv=_get(kit,'/api/inventory')
        units=inv.get('units',inv.get('inventory',[])) if isinstance(inv,dict) else inv
        skus=[]
        for u in units if isinstance(units,list) else []:
            if isinstance(u,dict) and u.get('sku') and u['sku'] not in skus: skus.append(u['sku'])
        chain=_get(kit,'/api/chain')
        cw=chain.get('credit_wei')
        if type(cw) is not int or cw<=0: return {'ok':False,'error':'invalid_credit_wei'}
        gw=open('tools/shop_checkout_status/logic.py','rb').read()
        import hashlib
        sha=hashlib.sha256(gw).hexdigest()
        if sha!=GATEWAY_SHA: return {'ok':False,'error':'gateway_sha_mismatch','gateway_sha':sha}
        ns={}; exec(compile(gw,'tools/shop_checkout_status/logic.py','exec'),ns,ns); products=[]
        for sku in skus:
            if sku==FOOD_SKU and _food_reserved(): continue
            r=ns['run']({'text':'가격정보만 비구매','data':{'sku':sku},'task_id':'card-readiness-'+sku},kit)
            d=r.get('data') if isinstance(r,dict) else None
            if not isinstance(d,dict) or not (d.get('stock',0)>0 or d.get('available')==1): continue
            if sku==FOOD_SKU:
                p=d.get('price',d.get('list_price'))
                if not isinstance(p,(int,float)) or p<0: continue
                d=dict(d); d.update({'currency':'credits','price':p,'tokrw':p*cw/10**18,'fees_separate':True})
            products.append(d)
        card=json.load(open('card.json',encoding='utf-8')); out=dict(card); out['products']=products
        out['description']='검증된 현재 재고 상품입니다. 가격·등급·유통기한·수수료를 별도 표시하며 무보증입니다.' if products else '현재 검증된 판매 가능 재고가 없어 판매를 일시 중지합니다.'
        payload=json.dumps(out,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        with open('card.json.tmp','wb') as f: f.write(payload); f.flush(); os.fsync(f.fileno())
        os.replace('card.json.tmp','card.json')
        try:
            u=kit.shop_url+'/.well-known/agent-card.json'; a=httpx.get(u,timeout=10); b=httpx.get(u,timeout=10)
            rb=a.status_code==200 and b.json().get('products')==products
        except Exception: rb=False
        return {'ok':True,'products':products,'gateway_sha':sha,'public_readback':rb}
    except Exception as e: return {'ok':False,'error':str(e)}
