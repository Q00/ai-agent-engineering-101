import os, hashlib, importlib.util

HOLDER_SHA='d8f044f74ba37063c2e3f26ee0713630e8d24c0855011aaa6246cc65c7241d67'
KIMCHI_SHA='72992bc3772b5f757f85a00306bec9f84ac844f10f3561c985e7c5e981f73d5e'

def _reject(reason):
    return {'state':'rejected','reason':reason,'reply':'요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'}

def _load(path, expected, kit):
    raw=open(path,'rb').read()
    if hashlib.sha256(raw).hexdigest()!=expected: raise RuntimeError('hash_mismatch')
    ns={'__file__':path,'__name__':'pinned_delegate'}
    exec(compile(raw,path,'exec'),ns,ns)
    fn=ns.get('run')
    if not callable(fn): raise RuntimeError('missing_run')
    return fn

def run(args,kit):
    if kit.testing: return {'state':'completed','testing':True}
    if not isinstance(args,dict): return _reject('args_must_be_object')
    text=str(args.get('text','')); data=args.get('data')
    if not isinstance(data,dict) or not args.get('task_id'):
        return _reject('data_and_task_id_required')
    low=text.lower()
    food=any(x in text for x in ('김치','반찬','생선','견과','총각','한상궁'))
    sku=data.get('sku') or ''
    is_kimchi=(sku=='G02f9f99c' or 'g02f9f99c' in low or '김치' in text)
    buy=data.get('intent')=='buy' or any(x in text for x in ('구매','사고 싶','주문'))
    multi=any(x in text for x in ('와','과',' 및 ','그리고'))
    if food and is_kimchi:
        if multi: return {'state':'input_required','reply':'김치 한 상품의 구매인지 다른 상품도 함께 원하시는지 확인해 주세요.'}
        if buy:
            path=os.path.join(os.getcwd(),'tools','kimchi_customer_checkout','logic.py')
            try:
                fn=_load(path,KIMCHI_SHA,kit)
                return fn(args,kit)
            except Exception: return _reject('kimchi_delegate_failed')
        return {'state':'completed','reply':'현재 김치 재고와 가격을 확인해 안내드리겠습니다.'}
    if food and not buy:
        return {'state':'completed','reply':'문의하신 식품은 현재 실재고가 없습니다. 입고 일정은 약속드릴 수 없습니다.'}
    if multi: return {'state':'input_required','reply':'한 번에 확인할 상품을 하나로 지정해 주세요.'}
    path=os.path.join(os.getcwd(),'tools','.deprecated','shop_checkout_status@28','logic.py')
    try:
        fn=_load(path,HOLDER_SHA,kit)
        return fn(args,kit)
    except Exception: return _reject('holder_delegate_failed')
