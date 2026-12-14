def test(run, kit):
    f = run.__globals__['same_use']
    x = {'name':'백미 쌀 5kg','grade':'A','units':[{'hours':30,'price':100,'unit':'u'}]}
    c = {'t':'쌀 5kg 없으면 다른 상품 괜찮아요','lines':[x]}
    assert f(c,['새청무 쌀 5kg']) == x
    assert f(dict(c,t='쌀 5kg 주세요'),['새청무 쌀 5kg']) is None
    assert f(dict(c,t='쌀 2kg 없으면 다른 상품 괜찮아요'),['새청무 쌀 2kg']) is None
    assert f(dict(c,t='쌀 5kg 대체 안 됩니다'),['새청무 쌀 5kg']) is None
    assert f(dict(c,lines=[dict(x,units=[{'hours':30,'price':100,'reserved':True}])]),['새청무 쌀 5kg']) is None
    assert f(dict(c,args={'qty':2}),['새청무 쌀 5kg']) is None
