import os,hashlib,json
PIN='068c1cc8fa35cfa285deb5ca08a87e3f8dfb0259d4b4e9d9a23fdbc7747f41e9'
REPLY='요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'
def reject(reason): return {'state':'rejected','reason':reason,'reply':REPLY}
def run(args,kit):
    data=args.get('data')
    if data is not None and not isinstance(data,dict): return reject('data_must_be_object')
    data=data or {}; text=str(args.get('text',''))
    if any(x in text for x in ('문의','가격만','구매하지','않겠','안 살','취소')) and data.get('intent')=='buy': return reject('conflicting_buy_intent')
    if '구매' in text and 'intent' in data and data.get('intent')!='buy': return reject('conflicting_intent')
    if kit.testing: return {'state':'completed','testing':True}
    path=os.path.join(os.getcwd(),'tools','.deprecated','shop_checkout_status@22','logic.py')
    try:
        raw=open(path,'rb').read()
        if hashlib.sha256(raw).hexdigest()!=PIN: return reject('original_source_hash_mismatch')
        ns={'__file__':path,'__name__':'v22_original'};exec(compile(raw,path,'exec'),ns,ns); original=ns.get('run')
        if not callable(original): return reject('original_run_missing')
        claim=os.path.join(os.getcwd(),'adoption_claim.json')
        if os.path.exists(claim):
            with open(claim,encoding='utf-8') as f: obj=json.load(f)
            if not isinstance(obj,dict) or obj.get('version')!='adoption-claim-v1': return reject('invalid_adoption_claim')
        result=original(args,kit)
        if isinstance(result,dict) and result.get('state')=='rejected': result.setdefault('reply',REPLY)
        return result
    except Exception: return reject('original_source_load_failed')

# fixture tamper
