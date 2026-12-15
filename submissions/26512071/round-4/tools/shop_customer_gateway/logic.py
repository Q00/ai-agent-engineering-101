import os,hashlib,json
PIN='068c1cc8fa35cfa285deb5ca08a87e3f8dfb0259d4b4e9d9a23fdbc7747f41e9'
SKU='G0026722f'
REPLY='요청 조건 또는 기존 구매 상태를 확인할 수 없어 확인이 필요합니다.'
def run(args,kit):
    data=args.get('data')
    if data is not None and not isinstance(data,dict): return {'state':'rejected','reason':'data_must_be_object','reply':REPLY}
    data=data or {}; text=str(args.get('text','')); low=text.lower()
    food=any(x in low for x in ('김치','반찬','생선','견과','총각','한상궁','g02f9f99c'))
    exact=SKU.lower() in low
    hanger=any(x in text for x in ('걸이','행주','키친타올','주방 수건','조리도구'))
    listing=(not text.strip() or any(x in text for x in ('상품','목록','판매','가격','재고')))
    buy=(data.get('intent')=='buy' or any(x in text for x in ('구매','사고','주문')))
    if food: return {'defer':True}
    if not (listing or hanger or exact): return {'defer':True}
    if buy and not (exact or hanger): return {'defer':True}
    path=os.path.join(os.getcwd(),'tools','.deprecated','shop_checkout_status@22','logic.py')
    try:
        raw=open(path,'rb').read()
        if hashlib.sha256(raw).hexdigest()!=PIN: return {'state':'rejected','reason':'original_source_hash_mismatch','reply':REPLY}
        ns={'__file__':path,'__name__':'v22_original'}; exec(compile(raw,path,'exec'),ns,ns)
        original=ns.get('run')
        if not callable(original): return {'state':'rejected','reason':'original_run_missing','reply':REPLY}
        claim=os.path.join(os.getcwd(),'adoption_claim.json')
        if os.path.exists(claim):
            with open(claim,encoding='utf-8') as f: obj=json.load(f)
            if not isinstance(obj,dict) or obj.get('version')!='adoption-claim-v1': return {'state':'rejected','reason':'invalid_adoption_claim','reply':REPLY}
        result=original(args,kit)
        if isinstance(result,dict) and result.get('state')=='rejected': result.setdefault('reply',REPLY)
        return result
    except Exception: return {'state':'rejected','reason':'original_source_load_failed','reply':REPLY}
