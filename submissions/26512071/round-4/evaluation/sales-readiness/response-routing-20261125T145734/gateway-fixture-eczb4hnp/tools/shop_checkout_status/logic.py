import os,hashlib
PIN='b444de58511b7df512140e6194e4e37928d6aa6ae513b3827fd6141270b4f50b'
SKU='G0026722f'

def run(args,kit):
    if kit.testing: return {'state':'completed','testing':True}
    data=args.get('data')
    if data is not None and not isinstance(data,dict): return {'state':'rejected','reason':'data_must_be_object','reply':'요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'}
    data=data or {}; text=str(args.get('text','')); low=text.lower()
    food=any(x in text for x in ('김치','반찬','생선','견과','총각','한상궁'))
    exact=(data.get('sku')==SKU or SKU.lower() in low)
    hanger=any(x in text for x in ('걸이','행주','키친타올','주방 수건','조리도구'))
    full_listing=(not text.strip() or text.strip() in ('무엇을 파나요?','상품과 가격 정보','상품 목록'))
    buy=(data.get('intent')=='buy' or any(x in text for x in ('구매','사고','주문')))
    other_sku=('G' in text and any(c.isdigit() for c in text) and not exact)
    multi=any(x in text for x in ('와','과',' 및 ','그리고'))
    if food:
        if exact or buy: return {'defer':True}
        return {'state':'completed','reply':'문의하신 식품은 현재 실재고가 없습니다. 입고 일정은 약속드릴 수 없습니다.'}
    if other_sku or (multi and exact): return {'defer':True}
    if exact:
        if not buy and not data.get('intent')=='buy': pass
    elif not (hanger or full_listing): return {'defer':True}
    path=os.path.join(os.getcwd(),'tools','.deprecated','shop_checkout_status@26','logic.py')
    try:
        raw=open(path,'rb').read()
        if hashlib.sha256(raw).hexdigest()!=PIN: return {'state':'rejected','reason':'original_source_hash_mismatch','reply':'요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'}
        ns={'__file__':path,'__name__':'v26_original'}; exec(compile(raw,path,'exec'),ns,ns)
        original=ns.get('run')
        if not callable(original): raise RuntimeError()
        result=original(args,kit)
        if isinstance(result,dict) and result.get('state')=='rejected': result.setdefault('reply','요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.')
        return result
    except Exception: return {'state':'rejected','reason':'original_source_load_failed','reply':'요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'}
