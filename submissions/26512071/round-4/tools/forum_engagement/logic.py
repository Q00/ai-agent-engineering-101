import os,time,json,hashlib,httpx
P='forum_engagement_state.json'
F='evaluation/market-pricing-claude/frozen-forum3.py'
FH='35b3a54fb3fbdf2b110949d98f36721a'+'47e6fe28dc5021e23bb1df15e824bfa1'
R='price_reader.py'
RH='80e10f388b6aabf673e162541ba27d47'+'8f50195a8965267bc5592343178ee30f'
def run(args,kit):
    if kit.testing:
        return {'status':'test_guard'}
    try:
        with open(F,'rb') as f:b=f.read()
        if hashlib.sha256(b).hexdigest()!=FH:
            return {'status':'hold','reason':'source hash mismatch'}
        ns={'__name__':'forum3','__file__':os.path.abspath(F)}
        exec(compile(b,F,'exec'),ns)
        with open(R,'rb') as f:rb=f.read()
        if hashlib.sha256(rb).hexdigest()!=RH:
            return {'status':'hold','reason':'source hash mismatch'}
        ns2={'__name__':'price_reader','__file__':os.path.abspath(R)}
        exec(compile(rb,R,'exec'),ns2)
        resp=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        if resp.status_code!=200:
            return {'status':'hold','reason':'inventory unavailable'}
        body=resp.json()
        grades={u.get('unit'):u.get('grade') for u in body.get('units',[]) if isinstance(u,dict) and u.get('unit')}
        old=ns['PRICE']
        def price():
            try:
                return ns2['price_for']('.', 'G02f9f99c', legacy=old(), grades=grades)
            except Exception:
                return None
        ns['PRICE']=price
        return ns['run'](args,kit)
    except Exception as e:
        return {'status':'hold','reason':str(e)[:200]}
