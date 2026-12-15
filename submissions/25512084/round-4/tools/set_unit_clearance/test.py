def test(run,kit):
    g=run.__globals__; patch=g['patch']; validate=g['validate']
    src='def find_unit(u,sku,ug,p,left,budget=None):\n    for _ in [0]:\n        if budget is not None and p>budget:continue\n        return p\n'
    a=('u-e','g1','C',4000.0); b=('u-b','g2','B',5000.0)
    first,n=patch(src,a,3200,1000); assert n==1
    out,n=patch(first,b,5000,1000); assert n==2 and patch(out,b,5000,1000)==(out,2)
    ns={}; exec(out,ns); f=ns['find_unit']
    e={'unit':'u-e','sku':'G1','grade':'C','expires_at':4000.0,'list_price':9000}; bread={'unit':'u-b','expires_at':5000.0}
    assert validate(e,'u-e','g1','C',3200,1000)==a
    assert f(e,'g1','C',3990,3000,3200)==3200 and f(bread,'g2','B',6508,4000,5000)==5000
    assert f(bread,'g2','B',6508,86401)==6508 and f(dict(bread,expires_at=5001),'g2','B',6508,4000)==6508
    assert f(bread,'g2','C',6508,4000)==6508 and f(bread,'g2','B',4990,4000)==4990
    assert patch(out,b,4900,4000)[1]==1
    try: validate(e,'u-e','g1','C',3200,4000)
    except ValueError: pass
    else: assert False
