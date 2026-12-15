def test(run,kit):
    g=run.__globals__; patch=g['patch']; validate=g['validate']
    src='def find_unit(u,sku,ug,p,left,budget=None):\n    for _ in [0]:\n        if budget is not None and p>budget:continue\n        return p\n'
    key=('u-1','g123','C',4000.0); out=patch(src,key,3390); assert patch(out,key,3390)==out
    ns={}; exec(out,ns); f=ns['find_unit']; u={'unit':'u-1','expires_at':4000.0,'sku':'G123','grade':'C','list_price':5000}
    assert validate(u,'u-1','g123','C',3390,1000)==key
    assert f(u,'g123','C',4030,3000,3500)==3390
    assert f(u,'g123','B',4030,3000)==4030
    assert f(dict(u,unit='u-2'),'g123','C',4030,3000)==4030
    assert f(u,'g123','C',4030,-1)==4030
    assert f(u,'g123','C',3000,3000)==3000
    try: validate(u,'u-1','g123','C',3390,4000)
    except ValueError: pass
    else: assert False
