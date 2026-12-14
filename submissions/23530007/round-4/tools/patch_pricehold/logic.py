import os
P='state/a2a_price_v14.py'
A="hold = float(_g(params if isinstance(params, dict) else {}, ['hold_seconds'], 240) or 240)"
B="hold = float(_g(params if isinstance(params, dict) else {}, ['price_hold_seconds'], 0) or _g(params if isinstance(params, dict) else {}, ['hold_seconds'], 240) or 240)"
C="if v and now - float(v[1]) < hold and int(v[0]) >= own and not last:"
D="if v and now - float(v[1]) < hold and int(v[0]) >= own and int(v[0]) <= q['price'] and not last:"
def patch(src):
    if src.count(A)!=1 or src.count(C)!=1:
        raise ValueError('patch point missing')
    return src.replace(A,B).replace(C,D)
def run(args, kit):
    src=open(P,encoding='utf-8').read()
    if 'price_hold_seconds' in src:
        return {'ok':True,'note':'already patched'}
    new=patch(src)
    compile(new,P,'exec')
    if kit.testing or not args.get('apply'):
        return {'ok':True,'would_patch':True}
    open('state/a2a_price_v14_bak_hold.py','w',encoding='utf-8').write(src)
    open(P+'.tmp','w',encoding='utf-8').write(new)
    os.replace(P+'.tmp',P)
    return {'ok':True,'patched':True}
