def test(run,kit):
    import re
    src='def choose(core,sk,got,inv,cn,now,grade,budget,q):\n    if not got:\n        res,why=core.pick6(q,inv,cn,now,grade,budget)\n        if res:got=res\n    return got\n'
    p=run({'fixture':src},kit)['source'];ns={};exec(p,ns)
    class C:
        def find_unit(self,inv,cn,s,g,n,b):
            for sku,grade,price in inv:
                if s==sku and g==grade and price<=b:return (sku,grade,price)
        def pick6(self,*args):return 'natural','ok'
    c=C();f=ns['choose'];inv=[('g08f8a849','B',11900)];s=re.match(r'.+','G08f8a849')
    assert f(c,s,None,inv,{},0,'B',11900,'q')==inv[0]
    assert f(c,s,'stale',inv,{},0,'B',11899,'q') is None
    assert f(c,None,None,inv,{},0,'B',12000,'q')=='natural'
    assert run({'fixture':p},kit)['source']==p
