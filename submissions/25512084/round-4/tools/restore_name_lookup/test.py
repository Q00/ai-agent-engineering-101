def test(run,kit):
    import re
    from types import SimpleNamespace
    g=run.__globals__;ns={'re':re,'_kw':lambda x:{'쌀'} if any(k in x for k in ['쌀','새청무','백미']) else {'계란'} if '계란' in x else set()}
    exec(g['HELPER'],ns)
    inv=[{'sku':'g1','name':'독도사랑 새청무 쌀 5kg'},{'sku':'g2','name':'국산 백미 쌀 2kg'},{'sku':'g3','name':'계란 20구'}]
    c=SimpleNamespace(find_unit=lambda i,n,s,g,t,b:(s,g,b));f=ns['_named_unit']
    assert f('새청무 5kg',inv,{},0,'B',11900,c)==('g1','B',11900)
    assert f('백미 쌀 2000g',inv,{},0,'C',None,c)==('g2','C',None)
    assert f('쌀',inv,{},0,None,None,c) is None
    assert f('40구 계란',inv,{},0,None,None,c) is None
    assert f('20구',inv,{},0,None,None,c) is None
    return {'ok':True}
