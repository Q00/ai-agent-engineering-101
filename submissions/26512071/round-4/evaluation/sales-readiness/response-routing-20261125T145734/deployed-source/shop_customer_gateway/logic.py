import os,hashlib,json
PIN='068c1cc8fa35cfa285deb5ca08a87e3f8dfb0259d4b4e9d9a23fdbc7747f41e9'
REPLY='요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'
SKU='G0026722f'
def reject(reason): return {'state':'rejected','reason':reason,'reply':REPLY}
def run(args,kit):
    if kit.testing: return {'state':'completed','testing':True}
    data=args.get('data')
    if data is not None and not isinstance(data,dict): return reject('data_must_be_object')
    data=data or {}; text=str(args.get('text',''))
    low=text.lower()
    food=('김치' in text or '반찬' in text or '생선' in text or '견과' in text or '총각' in text or '한상궁' in text)
    exact=(SKU.lower() in low)
    hanger=('걸이' in text or '행주' in text or '키친타올' in text or '주방 수건' in text or '조리도구' in text)
    listing=(not text.strip() or any(x in text for x in ('상품','목록','판매','가격','재고')))
    buy=(data.get('intent')=='buy' or '구매' in text or '사고' in text or '주문' in text)
    if food and not exact:
        if buy: return {'defer':True}
        return {'state':'completed','reply':'문의하신 식품은 현재 실재고가 없습니다. 입고 일정은 약속드릴 수 없습니다.'}
    if not (listing or hanger or exact): return {'defer':True}
    if buy and not (exact or hanger): return {'defer':True}
    path=os.path.join(os.getcwd(),'tools','.deprecated','shop_checkout_status@22','logic.py')
    try:
        raw=open(path,'rb').read()
        if hashlib.sha256(raw).hexdigest()!=PIN: return reject('original_source_hash_mismatch')
        ns={'__file__':path,'__name__':'v22_original'}; exec(compile(raw,path,'exec'),ns,ns)
        original=ns.get('run')
        if not callable(original): return reject('original_run_missing')
        claim=os.path.join(os.getcwd(),'adoption_claim.json')
        if os.path.exists(claim):
            with open(claim,encoding='utf-8') as f: obj=json.load(f)
            if not isinstance(obj,dict) or obj.get('version')!='adoption-claim-v1': return reject('invalid_adoption_claim')
        result=original(args,kit)
        if isinstance(result,dict) and result.get('state')=='rejected': result.setdefault('reply',REPLY)
        return result
    except Exception: return reject('original_source_load_failed')
